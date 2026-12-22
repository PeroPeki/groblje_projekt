"""Demo podaci (P-40): izmišljeni partner, serija DEMO-01, grobovi, mediji i poruke.

Poziva ga naredba `napuni_demo`. Sadržaj je u demo/sadrzaj.json, a slike i
video u demo/slike/ i demo/video/ (napravila ih je skripta demo/napravi_datoteke.py).

- Briše se samo ono što je naredba sama stvorila: partner s napomenom
  OZNAKA_DEMO, njegove serije, pločice i grobovi. Demo korisnici se ne brišu,
  nego ponovno koriste.
- Kodovi pločica ostaju isti pri ponovnom pokretanju, da ispisani demo QR kodovi
  i dalje vrijede. Lozinka groba i aktivacijski kodovi su novi svaki put (secrets),
  osim ako je lozinka zadana; u bazi su samo njihovi hashevi.
- Mediji prolaze istu provjeru i obradu kao upload (mediji.kvote, mediji.obrada),
  samo sinkrono, bez qclustera.
- Uz DEMO_ULAZ=True (javni demo, aplikacija demo_ulaz) lozinka i aktivacijski kodovi
  nisu slučajni, nego izvedeni iz SECRET_KEY (demo_lozinka, demo_aktivacijski_kod),
  pa ih stranica /demo/ može izračunati i prikazati bez spremanja u čitljivom obliku.
"""

import json
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from knjiga.models import PorukaSjecanja
from korisnici.models import Korisnik
from mediji import pohrana
from mediji.kvote import MIME_VRSTE, odredi_mime, provjeri_kvotu, provjeri_velicinu
from mediji.models import Medij
from mediji.obrada import obradi_medij
from pristup.obiteljski_link import aktivni_link

from .kodovi import ABECEDA, DULJINA_AKTIVACIJSKOG_KODA, novi_aktivacijski_kod, novi_kod_plocice
from .models import Grob, Partner, Plocica, Pokojnik, SerijaPlocica, Srodnik
from .qr import link_za_kod

OZNAKA_DEMO = "DEMO: stvorila naredba napuni_demo. Pri ponovnom pokretanju briše se i stvara iznova."
MAPA_DEMO = Path(settings.BASE_DIR) / "demo"
ZONA = ZoneInfo("Europe/Zagreb")


class GreskaDemo(Exception):
    """Demo se ne može stvoriti; poruka je za osobu koja pokreće naredbu."""


@dataclass
class Redak:
    """Jedan redak ispisa i demo/demo_pristup.csv."""

    vrsta: str
    naziv: str
    kod: str = ""
    link: str = ""
    lozinka: str = ""
    aktivacijski_kod: str = ""


@dataclass
class Rezultat:
    retci: list[Redak] = field(default_factory=list)
    medija: int = 0


def nova_lozinka() -> str:
    """Lozinka demo groba: lako se prepisuje, a ipak je slučajna."""
    return "demo-" + "".join(secrets.choice(ABECEDA) for _ in range(6)).lower()


def _izvedeno(svrha: str, vrijednost: str, duljina: int) -> str:
    """Znakovi iz ABECEDE izvedeni HMAC-om iz SECRET_KEY.

    Samo za javni demo (DEMO_ULAZ): te vrijednosti ionako piše na stranici /demo/.
    Tako ih ne treba spremati u čitljivom obliku, a ostaju iste nakon dnevnog
    vraćanja demoa (i na ispisanim demo letcima).
    """
    otisak = salted_hmac(f"jezgra.demo.{svrha}", vrijednost).digest()
    return "".join(ABECEDA[bajt % len(ABECEDA)] for bajt in otisak[:duljina])


def demo_lozinka() -> str:
    """Lozinka demo grobova na javnom demou (ista za sve demo grobove)."""
    return "demo-" + _izvedeno("lozinka", "demo", 6).lower()


def demo_aktivacijski_kod(kod_plocice: str) -> str:
    """Aktivacijski kod neaktivirane demo pločice na javnom demou."""
    return _izvedeno("aktivacijski-kod", kod_plocice.upper(), DULJINA_AKTIVACIJSKOG_KODA)


def _aktivacijski_kod(kod_plocice: str) -> str:
    return demo_aktivacijski_kod(kod_plocice) if settings.DEMO_ULAZ else novi_aktivacijski_kod()


def ucitaj_sadrzaj(mapa: Path = MAPA_DEMO) -> dict:
    with open(mapa / "sadrzaj.json", encoding="utf-8") as datoteka:
        return json.load(datoteka)


def demo_partneri():
    return Partner.objects.filter(napomena=OZNAKA_DEMO)


def adresa_stranice() -> str:
    """Početak adrese (shema i domena) iz QR_BAZNI_URL, malim slovima."""
    dijelovi = urlsplit(settings.QR_BAZNI_URL)
    return f"{dijelovi.scheme}://{dijelovi.netloc}".lower()


def vrijeme_aktivacije(prije_mjeseci: int, dan: int, sat: int = 10) -> datetime:
    """Dan u mjesecu koji je `prije_mjeseci` prije trenutnog (zona Europe/Zagreb)."""
    sada = timezone.now().astimezone(ZONA)
    mjesec = sada.month - prije_mjeseci
    godina = sada.year
    while mjesec < 1:
        mjesec += 12
        godina -= 1
    return datetime(godina, mjesec, dan, sat, 0, tzinfo=ZONA)


# --- Provjere i brisanje -------------------------------------------------------------


def provjeri_sukobe(sadrzaj: dict) -> None:
    """Nikad ne diramo tuđe podatke: ako oznaka serije ili demo e-mail već pripada
    nečem što nije demo, naredba staje prije ikakve promjene."""
    oznaka = sadrzaj["serija"]["oznaka"]
    if SerijaPlocica.objects.filter(oznaka=oznaka).exclude(partner__napomena=OZNAKA_DEMO).exists():
        raise GreskaDemo(f"Serija {oznaka} već postoji i ne pripada demo partneru. Ništa nije promijenjeno.")
    for email in (sadrzaj["vlasnik"], sadrzaj["vlasnik_ostalih_grobova"], sadrzaj["korisnik_partnera"]):
        korisnik = Korisnik.objects.filter(email__iexact=email).first()
        if korisnik is None:
            continue
        if korisnik.is_staff or korisnik.is_superuser:
            raise GreskaDemo(f"{email} je administratorski račun. Ništa nije promijenjeno.")
        if korisnik.partner_id and not demo_partneri().filter(pk=korisnik.partner_id).exists():
            raise GreskaDemo(f"{email} je korisnik drugog partnera. Ništa nije promijenjeno.")


def postojeci_kodovi(partneri) -> tuple[dict[str, str], list[str]]:
    """Kodovi starog demoa: {naziv groba: kod} i ostali kodovi (redom stvaranja)."""
    po_grobu = {}
    # Redom pločica: demo grobovi nastaju prije grobova koje posjetitelji aktiviraju,
    # pa isti naziv kod posjetitelja ne preuzima kod pravog demo groba.
    grobovi = Grob.objects.filter(plocica__serija__partner__in=partneri).select_related("plocica")
    for grob in grobovi.order_by("plocica__pk"):
        po_grobu.setdefault(grob.naziv, grob.plocica.kod)
    zauzeti = set(po_grobu.values())
    ostali = [
        kod
        for kod in Plocica.objects.filter(serija__partner__in=partneri).order_by("stvoreno", "pk").values_list("kod", flat=True)
        if kod not in zauzeti
    ]
    return po_grobu, ostali


def obrisi_demo(partneri) -> None:
    """Briše samo demo partnera i sve što visi na njemu. Datoteke medija briše
    signal nakon commita (mediji.signali)."""
    for grob in Grob.objects.filter(Q(partner__in=partneri) | Q(plocica__serija__partner__in=partneri)):
        grob.delete()  # kroz model, da se pošalju signali za medije
    Plocica.objects.filter(serija__partner__in=partneri).delete()
    SerijaPlocica.objects.filter(partner__in=partneri).delete()
    for partner in partneri:
        partner.delete()


# --- Stvaranje -----------------------------------------------------------------------


def demo_korisnik(email: str, partner=None) -> Korisnik:
    korisnik = Korisnik.objects.filter(email__iexact=email).first()
    if korisnik is None:
        korisnik = Korisnik(email=email, username=email)
        korisnik.set_unusable_password()  # prijava je samo linkom na e-mail
    korisnik.partner = partner
    korisnik.save()
    return korisnik


class Kodovi:
    """Daje stare kodove pločica kad postoje, a nove kad ih nema."""

    def __init__(self, po_grobu, ostali):
        self.po_grobu = dict(po_grobu)
        self.ostali = list(ostali)
        self.rezervirani = set(po_grobu.values()) | set(ostali)

    def za_grob(self, naziv: str) -> str:
        return self.po_grobu.pop(naziv, None) or self.slobodan()

    def slobodan(self) -> str:
        # Prvo kodovi neaktiviranih, pa kodovi grobova koje su stvorili posjetitelji demoa.
        if self.ostali:
            return self.ostali.pop(0)
        if self.po_grobu:
            return self.po_grobu.pop(next(iter(self.po_grobu)))
        while True:
            kod = novi_kod_plocice()
            if kod not in self.rezervirani:
                return kod


def _datum(tekst):
    return date.fromisoformat(tekst) if tekst else None


def stvori_strukturu(sadrzaj: dict, lozinka: str, kodovi: Kodovi):
    """Sve osim medija, u jednoj transakciji. Vraća (retci, popis medija za obradu)."""
    p = sadrzaj["partner"]
    partner = Partner.objects.create(
        naziv=p["naziv"],
        postotak_provizije=Decimal(p["postotak_provizije"]),
        kontakt_ime=p.get("kontakt_ime", ""),
        kontakt_email=p.get("kontakt_email", ""),
        napomena=OZNAKA_DEMO,
    )
    s = sadrzaj["serija"]
    serija = SerijaPlocica.objects.create(
        partner=partner,
        oznaka=s["oznaka"],
        broj_komada=s["broj_komada"],
        maloprodajna_cijena=Decimal(s["maloprodajna_cijena"]),
        napomena="Demo serija (napuni_demo).",
    )
    vlasnik = demo_korisnik(sadrzaj["vlasnik"])
    vlasnik_ostalih = demo_korisnik(sadrzaj["vlasnik_ostalih_grobova"])
    korisnik_partnera = demo_korisnik(sadrzaj["korisnik_partnera"], partner=partner)

    broj_grobova = len(sadrzaj["grobovi"])
    if broj_grobova + sadrzaj["neaktiviranih_plocica"] != serija.broj_komada:
        raise GreskaDemo("U sadrzaj.json broj grobova i neaktiviranih pločica mora biti jednak broju komada serije.")

    retci, mediji, pokojnici_po_kljucu, srodnici = [], [], {}, []
    sada = timezone.now()
    for g in sadrzaj["grobovi"]:
        aktivirana = vrijeme_aktivacije(g["aktivacija_prije_mjeseci"], g["aktivacija_dan"])
        plocica = Plocica(serija=serija, kod=kodovi.za_grob(g["naziv"]), status=Plocica.Status.AKTIVIRANA, aktivirana_u=aktivirana)
        plocica.postavi_aktivacijski_kod(novi_aktivacijski_kod())  # iskorišten, nigdje se ne ispisuje
        plocica.save()
        grob = Grob(
            plocica=plocica,
            partner=partner,  # kao pri aktivaciji: partner se kopira sa serije
            naziv=g["naziv"],
            oznaka_grobnog_mjesta=g["oznaka_grobnog_mjesta"],
            vlasnik_ime=g["vlasnik_ime"],
            kontakt_za_prijavu=vlasnik_ostalih if g.get("vlasnik_ostalih") else vlasnik,
        )
        grob.postavi_lozinku(lozinka)
        grob.save()
        Grob.objects.filter(pk=grob.pk).update(stvoreno=aktivirana)

        for redoslijed, po in enumerate(g["pokojnici"], start=1):
            pokojnik = Pokojnik.objects.create(
                grob=grob,
                ime=po["ime"],
                prezime=po["prezime"],
                datum_rodjenja=_datum(po.get("datum_rodjenja")),
                datum_smrti=_datum(po.get("datum_smrti")),
                biografija=po.get("biografija", ""),
                redoslijed=redoslijed,
            )
            # Pokojnici su uneseni pri aktivaciji, da mjesečni izvještaj (OP-2) bude uvjerljiv.
            Pokojnik.objects.filter(pk=pokojnik.pk).update(stvoreno=aktivirana)
            pokojnici_po_kljucu[po["kljuc"]] = pokojnik
            srodnici += [(pokojnik, sr) for sr in po.get("srodnici", [])]
            for n, poruka in enumerate(po.get("poruke", [])):
                # Danju, a ne u sat pokretanja naredbe; nikad prije aktivacije.
                dan = (sada - timedelta(days=poruka["prije_dana"])).astimezone(ZONA)
                dan = dan.replace(hour=9 + (3 * n) % 10, minute=(17 * n) % 60, second=0, microsecond=0)
                stvoreno = min(max(aktivirana + timedelta(hours=n + 1), dan), sada)
                status = PorukaSjecanja.Status(poruka["status"])
                nova = PorukaSjecanja.objects.create(pokojnik=pokojnik, ime_autora=poruka["autor"], tekst=poruka["tekst"], status=status)
                odluceno = stvoreno + timedelta(hours=5) if status != PorukaSjecanja.Status.NA_CEKANJU else None
                PorukaSjecanja.objects.filter(pk=nova.pk).update(stvoreno=stvoreno, odluceno_u=odluceno)
            for redni, m in enumerate(po.get("slike", []) + po.get("videi", []), start=1):
                mediji.append((pokojnik, m["datoteka"], m.get("opis", ""), redni))

        link = link_za_kod(plocica.kod)
        retci.append(Redak("grob", grob.naziv, plocica.kod, link, lozinka=lozinka))
        if g.get("obiteljski_link"):
            token = aktivni_link(grob).token
            putanja = reverse("pristup:obiteljski_link", kwargs={"kod": plocica.kod, "token": token})
            retci.append(Redak("obiteljski link", grob.naziv, plocica.kod, adresa_stranice() + putanja))

    V = Srodnik.VrstaSrodstva
    for redoslijed, (pokojnik, sr) in enumerate(srodnici, start=1):
        if "pokojnik" in sr:
            Srodnik.objects.create(
                pokojnik=pokojnik, vrsta_srodstva=V(sr["vrsta"]), povezani_pokojnik=pokojnici_po_kljucu[sr["pokojnik"]], redoslijed=redoslijed
            )
        else:
            Srodnik.objects.create(
                pokojnik=pokojnik,
                vrsta_srodstva=V(sr["vrsta"]),
                ime_i_prezime=sr["ime_i_prezime"],
                pristanak_na_prikaz=bool(sr.get("pristanak")),
                redoslijed=redoslijed,
            )

    for _i in range(sadrzaj["neaktiviranih_plocica"]):
        plocica = Plocica(serija=serija, kod=kodovi.slobodan())
        aktivacijski = _aktivacijski_kod(plocica.kod)
        plocica.postavi_aktivacijski_kod(aktivacijski)
        plocica.save()
        retci.append(Redak("neaktivirana", "", plocica.kod, link_za_kod(plocica.kod), aktivacijski_kod=aktivacijski))

    prijava = adresa_stranice() + reverse("vlasnik:prijava")
    retci.append(Redak("vlasnik", vlasnik.email, link=prijava))
    retci.append(Redak("vlasnik ostalih grobova", vlasnik_ostalih.email, link=prijava))
    retci.append(Redak("korisnik partnera", korisnik_partnera.email, link=prijava))
    return retci, mediji


def dodaj_medij(pokojnik, putanja: Path, opis: str, redoslijed: int) -> Medij:
    """Isti put kao upload iz preglednika (P-28 do P-30), samo bez R2 linka i sinkrono."""
    grob = pokojnik.grob
    mime = odredi_mime("", putanja.name)
    vrsta = MIME_VRSTE[mime]
    velicina = provjeri_velicinu(vrsta, putanja.stat().st_size)
    with transaction.atomic():
        Grob.objects.select_for_update().get(pk=grob.pk)
        provjeri_kvotu(grob, vrsta, velicina)
        medij = Medij.objects.create(
            pokojnik=pokojnik,
            vrsta=vrsta,
            status=Medij.Status.CEKA_UPLOAD,
            kljuc_izvornika=pohrana.kljuc_izvornika(grob.pk),
            velicina_bajtova=velicina,
            opis=opis,
            redoslijed=redoslijed,
        )
    with open(putanja, "rb") as datoteka:
        spremljeno = default_storage.save(medij.kljuc_izvornika, File(datoteka))
    if spremljeno != medij.kljuc_izvornika:
        default_storage.delete(spremljeno)
        raise GreskaDemo(f"Izvornik {putanja.name} nije spremljen pod očekivanim imenom.")
    Medij.objects.filter(pk=medij.pk).update(status=Medij.Status.U_OBRADI)
    ishod = obradi_medij(medij.pk)
    medij.refresh_from_db()
    if ishod != "gotovo":
        raise GreskaDemo(f"Obrada {putanja.name} nije uspjela: {medij.poruka_greske or ishod}")
    return medij


def napuni(lozinka: str | None = None, mapa: Path = MAPA_DEMO) -> Rezultat:
    sadrzaj = ucitaj_sadrzaj(mapa)
    lozinka = lozinka or (demo_lozinka() if settings.DEMO_ULAZ else nova_lozinka())
    provjeri_sukobe(sadrzaj)
    with transaction.atomic():
        stari = list(demo_partneri())
        kodovi = Kodovi(*postojeci_kodovi(stari))
        obrisi_demo(stari)
        retci, mediji = stvori_strukturu(sadrzaj, lozinka, kodovi)

    # Mediji nakon commita: obrada (ffmpeg) traje, a spremljene datoteke ionako nisu
    # dio transakcije. Ako nešto pukne, ponovno pokretanje sve briše i stvara iznova.
    for pokojnik, datoteka, opis, redoslijed in mediji:
        dodaj_medij(pokojnik, mapa / datoteka, opis, redoslijed)
    return Rezultat(retci=retci, medija=len(mediji))
