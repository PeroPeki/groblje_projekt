"""Koji su računi i grobovi demo (stvorila ih je naredba napuni_demo).

Demo se uvijek prepoznaje po partneru s oznakom OZNAKA_DEMO i po e-mailovima
iz demo/sadrzaj.json, a nikad po ID-u iz zahtjeva.
"""

from functools import lru_cache

from django.conf import settings
from django.contrib.auth.hashers import check_password

from jezgra import demo
from jezgra.models import Grob, Plocica
from korisnici.models import Korisnik

VLASNIK = "vlasnik"
PARTNER = "partner"
DEMO_DOMENA = "@example.com"


@lru_cache(maxsize=1)
def demo_emailovi() -> dict[str, str]:
    """{uloga: e-mail} iz demo/sadrzaj.json, malim slovima. Datoteka je u Gitu i ne mijenja se u radu."""
    sadrzaj = demo.ucitaj_sadrzaj()
    return {
        VLASNIK: sadrzaj["vlasnik"].lower(),
        PARTNER: sadrzaj["korisnik_partnera"].lower(),
        "vlasnik_ostalih_grobova": sadrzaj["vlasnik_ostalih_grobova"].lower(),
    }


@lru_cache(maxsize=1)
def naziv_glavnog_groba() -> str:
    """Prvi grob iz demo/sadrzaj.json („Obitelj Kovačić”) je onaj koji /demo/ pokazuje."""
    return demo.ucitaj_sadrzaj()["grobovi"][0]["naziv"]


def je_demo_korisnik(korisnik) -> bool:
    """Prijavljeni demo račun (za traku na vrhu stranice). Bez upita u bazu."""
    return bool(
        settings.DEMO_ULAZ
        and korisnik.is_authenticated
        and not (korisnik.is_staff or korisnik.is_superuser)
        and (korisnik.email or "").lower() in demo_emailovi().values()
    )


def demo_grobovi():
    return Grob.objects.filter(partner__napomena=demo.OZNAKA_DEMO)


def je_demo_grob(kod: str) -> bool:
    """Pripada li grob s tim kodom demo partneru (i grobovi koje su posjetitelji
    demoa sami aktivirali na demo pločicama)."""
    return demo_grobovi().filter(plocica__kod=kod).exists()


def demo_racun(uloga: str):
    """Račun u koji vodi gumb „Uđi kao demo …”, ili None ako demo nije pripremljen.

    Prolazi samo račun s e-mailom iz demo/sadrzaj.json koji je stvarno vezan uz
    demo partnera, nije administrator ni isključen, i nema ništa izvan demoa.
    """
    email = demo_emailovi().get(uloga)
    if uloga not in (VLASNIK, PARTNER) or not email or not email.endswith(DEMO_DOMENA):
        return None
    racuni = Korisnik.objects.filter(email__iexact=email, is_active=True, is_staff=False, is_superuser=False)
    if uloga == VLASNIK:
        racuni = racuni.filter(partner__isnull=True, grobovi__partner__napomena=demo.OZNAKA_DEMO)
    else:
        racuni = racuni.filter(partner__napomena=demo.OZNAKA_DEMO)
    racun = racuni.order_by("pk").first()
    if racun is None or racun.grobovi.exclude(partner__napomena=demo.OZNAKA_DEMO).exists():
        return None
    return racun


@lru_cache(maxsize=64)
def _odgovara(vrijednost: str, hash_: str) -> bool:
    # Hash se računa sporo (namjerno). Rezultat se pamti po hashu, pa stranica /demo/
    # ne troši procesor na svaki posjet; nova lozinka znači novi hash i novu provjeru.
    return check_password(vrijednost, hash_)


def glavni_grob():
    return demo_grobovi().filter(naziv=naziv_glavnog_groba()).select_related("plocica").order_by("pk").first()


def lozinka_za_prikaz(grob) -> str:
    """Izvedena demo lozinka, ali samo ako je baš ona lozinka groba (inače prazno)."""
    lozinka = demo.demo_lozinka()
    return lozinka if grob is not None and _odgovara(lozinka, grob.lozinka_hash) else ""


def neaktivirana_za_prikaz():
    """(kod pločice, aktivacijski kod) prve neaktivirane demo pločice čiji kod znamo izvesti."""
    plocice = Plocica.objects.filter(
        serija__partner__napomena=demo.OZNAKA_DEMO, status=Plocica.Status.NEAKTIVIRANA
    ).order_by("stvoreno", "pk")[:10]
    for plocica in plocice:
        aktivacijski = demo.demo_aktivacijski_kod(plocica.kod)
        if _odgovara(aktivacijski, plocica.aktivacijski_kod_hash):
            return plocica.kod, aktivacijski
    return None
