"""Javni pogledi: što posjetitelj vidi kad skenira QR kod na grobu."""

import logging

from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from aktivacija.views import ekran_unosa_koda
from jezgra.models import Grob, Plocica
from knjiga.prikaz import podaci_za_knjigu
from mediji import prikaz as mediji

from .forms import POLJE_MAMAC, LozinkaForm, ZahtjevForm
from .kolacici import dodijeli_pristup, ima_kolacic_pristupa, ima_pristup
from .models import NeuspjeliPokusaj, ObiteljskiLink
from .ogranicenja import (
    ip_posjetitelja,
    je_zakljucano,
    odgovor_blokade,
    prikaz_cekanja,
    zabiljezi_neuspjeh,
)

log = logging.getLogger(__name__)

# Grob posjetitelju postoji samo ako je njegova pločica aktivirana.
AKTIVIRANI_GROBOVI = Grob.objects.filter(
    plocica__status=Plocica.Status.AKTIVIRANA
).select_related("partner", "plocica")


def na_kanonsku_adresu(request, kod, pokojnik_id=None):
    """Preusmjerava /G/k7m4qx i slične zapise na /g/K7M4QX/ (odluka 18)."""
    if pokojnik_id is None:
        return redirect("pristup:grob", kod=kod.upper())
    return redirect("pristup:profil", kod=kod.upper(), pokojnik_id=pokojnik_id)


def zakljucani_ekran(request, grob, kod, poruka=None):
    """Zaključani ekran s formom za lozinku groba (odluka 5).

    Predlošku se namjerno šalju samo naziv groba i naziv partnera, a ne cijeli
    grob: tako se u predlošku ne mogu slučajno prikazati pokojnici.
    """
    forma = LozinkaForm(request.POST or None)
    if request.method == "POST" and forma.is_valid():
        ip = ip_posjetitelja(request)
        minuta = je_zakljucano(NeuspjeliPokusaj.Vrsta.LOZINKA, grob.pk, ip)
        if minuta:
            # Dok traje blokada, lozinka se uopće ne provjerava (ni točna ne prolazi).
            return odgovor_blokade(request, minuta)
        if grob.provjeri_lozinku(forma.cleaned_data["lozinka"]):
            # Post/Redirect/Get: nakon točne lozinke vraćamo se na istu adresu.
            odgovor = redirect(request.get_full_path())
            dodijeli_pristup(odgovor, grob)
            return odgovor
        zabiljezi_neuspjeh(NeuspjeliPokusaj.Vrsta.LOZINKA, grob.pk, ip)
        forma.add_error("lozinka", _("Lozinka nije točna."))

    kontekst = {
        "naziv_groba": grob.naziv,
        "naziv_partnera": grob.partner.naziv,
        "kod": kod,
        "forma": forma,
        "url_zahtjeva": reverse("pristup:zahtjev", kwargs={"kod": kod}),
        "poruka": poruka,
    }
    return render(request, "javno/zakljucano.html", kontekst)


# sensitive_post_parameters: lozinka se ne ispisuje u izvještajima o greškama.
@sensitive_post_parameters("lozinka")
@never_cache
def grob(request, kod):
    """Stranica groba: popis pokojnika, ili odmah profil ako je pokojnik jedan."""
    grob = AKTIVIRANI_GROBOVI.filter(plocica__kod=kod).first()
    if grob is None:
        # Pločica ne postoji ILI još nije aktivirana: namjerno isti odgovor,
        # da se izvana ne može pogoditi koji kodovi postoje (odluka 8).
        return ekran_unosa_koda(request, kod)
    if not ima_pristup(request, grob):
        return zakljucani_ekran(request, grob, kod)

    pokojnici = list(grob.pokojnici.all())
    if len(pokojnici) == 1:
        return redirect("pristup:profil", kod=kod, pokojnik_id=pokojnici[0].pk)
    mediji.oznaci_profilne(pokojnici)  # pokojnik.vidljiva_profilna (Medij ili None)
    return render(request, "javno/grob.html", {"grob": grob, "kod": kod, "pokojnici": pokojnici})


def srodnici_za_prikaz(pokojnik) -> list[dict]:
    """Srodnici koje posjetitelj smije vidjeti (odluka 3a, GDPR).

    Filtrira se ovdje, a ne u predlošku: živuća osoba bez pristanka uopće ne
    dolazi do predloška, a za onu s pristankom šalju se samo ime i srodstvo.
    """
    srodnici = []
    for srodnik in pokojnik.srodnici.select_related("povezani_pokojnik__grob__plocica"):
        povezani = srodnik.povezani_pokojnik
        if povezani is not None:
            if povezani.grob.plocica.status != Plocica.Status.AKTIVIRANA:
                continue  # grob koji za posjetitelje ne postoji: ni ime ni link
            ime = str(povezani)
            url = reverse(
                "pristup:profil",
                kwargs={"kod": povezani.grob.plocica.kod, "pokojnik_id": povezani.pk},
            )
        elif srodnik.pristanak_na_prikaz:
            ime, url = srodnik.ime_i_prezime, None
        else:
            continue
        srodnici.append({"srodstvo": srodnik.get_vrsta_srodstva_display(), "ime": ime, "url": url})
    return srodnici


@sensitive_post_parameters("lozinka")
@never_cache
def profil(request, kod, pokojnik_id):
    """Profil jednog pokojnika. Pokojnik se traži samo unutar groba iz adrese."""
    grob = get_object_or_404(AKTIVIRANI_GROBOVI, plocica__kod=kod)
    # Pristup se provjerava PRIJE traženja pokojnika, da zaključani ekran ne
    # otkriva koji ID-evi pokojnika postoje.
    if not ima_pristup(request, grob):
        return zakljucani_ekran(request, grob, kod)

    pokojnik = get_object_or_404(grob.pokojnici, pk=pokojnik_id)
    kontekst = {
        "grob": grob,
        "kod": kod,
        "pokojnik": pokojnik,
        "srodnici": srodnici_za_prikaz(pokojnik),
        # Kad je pokojnik jedini, stranica groba samo vraća na ovaj profil,
        # pa link „natrag na grob” nema smisla.
        "ima_popis_pokojnika": grob.pokojnici.count() > 1,
        "knjiga": podaci_za_knjigu(pokojnik),  # odobrene poruke i forma (P-33)
        # slike, videi, profilna_slika: samo gotovi i neskriveni mediji (P-31)
        **mediji.za_profil(pokojnik),
    }
    return render(request, "javno/profil.html", kontekst)


@sensitive_post_parameters("lozinka")
@never_cache
def obiteljski_link(request, kod, token):
    """Ulaz obiteljskim linkom /g/<KOD>/o/<token>/ (P-23).

    Token se traži po jedinstvenom polju u bazi, i to samo među linkovima tog
    groba. Nakon ulaska preusmjeravamo na /g/<KOD>/, pa token ne ostaje u
    adresnoj traci, povijesti preglednika ni u snimkama zaslona.
    """
    grob = AKTIVIRANI_GROBOVI.filter(plocica__kod=kod).first()
    if grob is None:
        return ekran_unosa_koda(request, kod)  # isto kao /g/<KOD>/ za nepostojeću pločicu

    link = ObiteljskiLink.objects.filter(token=token, grob=grob, aktivan=True).first()
    if link is None:
        if ima_pristup(request, grob):
            return redirect("pristup:grob", kod=kod)
        # Lozinka upisana ovdje vraća na ovu adresu, a odatle (uz pristup) na grob.
        poruka = _("Ovaj link više ne vrijedi. Upišite lozinku ili zatražite pristup.")
        return zakljucani_ekran(request, grob, kod, poruka=poruka)

    odgovor = redirect("pristup:grob", kod=kod)
    if not ima_kolacic_pristupa(request, grob):
        # Postojeći kolačić (npr. od lozinke) ne mijenjamo: on ne ovisi o linku,
        # pa ne bi smio nestati kad vlasnik link poništi.
        dodijeli_pristup(odgovor, grob, link=link)
    return odgovor


# --- Zahtjev za pristup (P-24, OP-1) -------------------------------------------


def obavijesti_vlasnika(request, grob, zahtjev) -> None:
    """E-mail kontaktu za prijavu. E-mail posjetitelja se u njemu namjerno ne
    navodi: vidi se tek u vlasničkom dijelu, iza prijave."""
    kontekst = {
        "naziv_groba": grob.naziv,
        "ime": zahtjev.ime,
        "poruka": zahtjev.poruka,
        "link_zahtjeva": request.build_absolute_uri(
            reverse("vlasnik:zahtjevi", kwargs={"kod": grob.plocica.kod})
        ),
    }
    try:
        send_mail(
            _("Novi zahtjev za pristup: %(naziv)s") % {"naziv": " ".join(grob.naziv.split())},
            render_to_string("emailovi/zahtjev_za_pristup.txt", kontekst),
            None,
            [grob.kontakt_za_prijavu.email],
        )
    except Exception:
        # Zahtjev je spremljen i vidi se u vlasničkom dijelu i bez e-maila.
        log.exception("Slanje obavijesti o zahtjevu za pristup nije uspjelo.")


@never_cache
def zahtjev(request, kod):
    """„Zatraži pristup” sa zaključanog ekrana: ime, e-mail i poruka za vlasnika.

    Kao i zaključani ekran, stranica smije prikazati samo naziv groba i partnera.
    """
    grob = AKTIVIRANI_GROBOVI.filter(plocica__kod=kod).first()
    if grob is None:
        return ekran_unosa_koda(request, kod)  # isto kao /g/<KOD>/ za nepostojeću pločicu
    if ima_pristup(request, grob):
        return redirect("pristup:grob", kod=kod)

    forma = ZahtjevForm(request.POST or None)
    poslano = request.method == "GET" and request.GET.get("poslano") == "1"
    status = 200
    if request.method == "POST":
        if not forma.is_valid():
            status = 400
        elif request.POST.get(POLJE_MAMAC):
            # Bot je ispunio skriveno polje: odgovor je isti kao za uspjeh, ali ništa se ne sprema.
            poslano = True
        else:
            vrsta, ip = NeuspjeliPokusaj.Vrsta.ZAHTJEV, ip_posjetitelja(request)
            minuta = je_zakljucano(vrsta, grob.pk, ip)
            if minuta:
                forma.add_error(
                    None,
                    _("Poslano je previše zahtjeva. Pokušajte ponovno za %(cekanje)s.")
                    % {"cekanje": prikaz_cekanja(minuta)},
                )
                status = 429
            else:
                zabiljezi_neuspjeh(vrsta, grob.pk, ip)  # ovdje bilježi poslani zahtjev
                novi = forma.save(commit=False)
                novi.grob = grob
                novi.save()
                obavijesti_vlasnika(request, grob, novi)
                poslano = True

    kontekst = {
        "naziv_groba": grob.naziv,
        "naziv_partnera": grob.partner.naziv,
        "kod": kod,
        "forma": forma,
        "poslano": poslano,
        "polje_mamac": POLJE_MAMAC,
    }
    if request.htmx:
        # HTMX ne umeće odgovore 4xx, pa i greške idu sa 200.
        return render(request, "javno/_zahtjev.html", kontekst)
    if poslano and request.method == "POST":
        # Post/Redirect/Get: osvježavanje stranice ne šalje zahtjev ponovno.
        return redirect(reverse("pristup:zahtjev", kwargs={"kod": kod}) + "?poslano=1")
    return render(request, "javno/zahtjev.html", kontekst, status=status)


# Kao profil: privatni sadržaj se ne sprema u predmemoriju, a lozinka sa
# zaključanog ekrana ne ide u izvještaj o grešci.
@sensitive_post_parameters("lozinka")
@never_cache
def slika(request, kod, pokojnik_id, medij_id):
    """Veliki prikaz jedne slike s „Prethodna” i „Sljedeća” (P-31), bez JavaScripta."""
    grob = get_object_or_404(AKTIVIRANI_GROBOVI, plocica__kod=kod)
    if not ima_pristup(request, grob):
        return zakljucani_ekran(request, grob, kod)
    pokojnik = get_object_or_404(grob.pokojnici, pk=pokojnik_id)
    kontekst = {"grob": grob, "kod": kod, "pokojnik": pokojnik, **mediji.za_veliki_prikaz(pokojnik, int(medij_id))}
    return render(request, "javno/slika.html", kontekst)
