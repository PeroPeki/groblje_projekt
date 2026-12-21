"""Javni dio knjige sjećanja (P-33) i gumb „Prijavi” (P-34)."""

import logging
import re
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from jezgra.models import Grob
from pristup.kolacici import ima_pristup
from pristup.models import NeuspjeliPokusaj
from pristup.ogranicenja import (
    ip_posjetitelja,
    je_zakljucano,
    odgovor_blokade,
    prikaz_cekanja,
    zabiljezi_neuspjeh,
)
from mediji.models import Medij
from pristup.views import AKTIVIRANI_GROBOVI, zakljucani_ekran

from .forms import PorukaForm, PrijavaForm
from .models import PorukaSjecanja, PrijavaSadrzaja

log = logging.getLogger(__name__)

RAZMAK_OBAVIJESTI = timedelta(hours=1)  # vlasnik dobiva najviše jedan e-mail na sat


def _grob_i_pokojnik(request, kod, pokojnik_id):
    """Grob i pokojnik iz adrese, samo za posjetitelja koji ima pristup grobu.

    Bez pristupa je odgovor 404 prije traženja pokojnika, kao i kod profila:
    izravan POST ne smije otkriti ni koji ID-evi pokojnika postoje.
    """
    grob = get_object_or_404(AKTIVIRANI_GROBOVI, plocica__kod=kod)
    if not ima_pristup(request, grob):
        raise Http404
    return grob, get_object_or_404(grob.pokojnici, pk=pokojnik_id)


def _odgovor_forme(request, kod, pokojnik, forma, *, poslano=False, greska=None, status=200):
    kontekst = {"kod": kod, "pokojnik": pokojnik, "forma": forma, "poslano": poslano, "greska": greska}
    if request.htmx:
        # HTMX ne umeće odgovore 4xx, pa i greške idu sa statusom 200.
        return render(request, "javno/_knjiga_forma.html", kontekst)
    return render(request, "javno/knjiga_poruka.html", kontekst, status=status)


def obavijesti_vlasnika(request, grob, poruka) -> bool:
    """E-mail kontaktu za prijavu o novoj poruci, najviše jedan na sat po grobu.

    Provjera i bilježenje vremena su jedan UPDATE s uvjetom u bazi. Kad dvije
    poruke stignu istovremeno, baza red zaključa za prvi UPDATE, a drugi nakon
    toga ponovno provjeri uvjet i ne promijeni ništa, pa e-mail šalje samo jedan.
    Čitanje vremena u Pythonu pa spremanje ovdje ne bi bilo sigurno.
    """
    sada = timezone.now()
    osvojeno = (
        Grob.objects.filter(pk=grob.pk)
        .filter(
            Q(zadnja_obavijest_poruka__isnull=True)
            | Q(zadnja_obavijest_poruka__lte=sada - RAZMAK_OBAVIJESTI)
        )
        .update(zadnja_obavijest_poruka=sada)
    )
    if not osvojeno:
        return False
    kod = grob.plocica.kod
    tekst = render_to_string(
        "emailovi/nova_poruka.txt",
        {
            "naziv_groba": grob.naziv,
            "pokojnik": str(poruka.pokojnik),
            "ime_autora": poruka.ime_autora,
            "pocetak_poruke": poruka.tekst,
            "link": request.build_absolute_uri(reverse("vlasnik:knjiga", kwargs={"kod": kod})),
        },
    )
    try:
        send_mail(
            _("Nova poruka u knjizi sjećanja"), tekst, None, [grob.kontakt_za_prijavu.email]
        )
    except Exception:
        # Poruka je spremljena; neuspjelo slanje ne smije srušiti zahtjev posjetitelja.
        log.exception("Slanje obavijesti o novoj poruci nije uspjelo.")
    return True


@never_cache
@require_POST
def nova_poruka(request, kod, pokojnik_id):
    grob, pokojnik = _grob_i_pokojnik(request, kod, pokojnik_id)
    vrsta = NeuspjeliPokusaj.Vrsta.PORUKA
    ip = ip_posjetitelja(request)
    minuta = je_zakljucano(vrsta, grob.pk, ip)
    if minuta:
        if not request.htmx:
            return odgovor_blokade(request, minuta)
        greska = _("Poslali ste previše poruka. Pokušajte ponovno za %(cekanje)s.") % {
            "cekanje": prikaz_cekanja(minuta)
        }
        return _odgovor_forme(request, kod, pokojnik, PorukaForm(request.POST), greska=greska)

    forma = PorukaForm(request.POST)
    if not forma.is_valid():
        return _odgovor_forme(request, kod, pokojnik, forma, status=400)

    zabiljezi_neuspjeh(vrsta, grob.pk, ip)  # ovdje bilježi poslanu poruku, ne neuspjeh
    if not forma.je_robot():
        poruka = PorukaSjecanja.objects.create(
            pokojnik=pokojnik,
            ime_autora=forma.cleaned_data["ime_autora"],
            tekst=forma.cleaned_data["tekst"],
        )
        obavijesti_vlasnika(request, grob, poruka)
    return _odgovor_forme(request, kod, pokojnik, None, poslano=True)


# --- Prijava sadržaja (P-34) ---------------------------------------------------

ID_IZ_ADRESE = re.compile(r"[0-9]{1,9}")


def _id_iz_adrese(vrijednost: str) -> int:
    if not ID_IZ_ADRESE.fullmatch(vrijednost):
        raise Http404
    return int(vrijednost)


def _prijavljeni_sadrzaj(pokojnik, upit):
    """(medij, poruka) iz ?medij=<id> ili ?poruka=<id>; bez oboje prijavljuje se profil.

    Prijaviti se smije samo ono što posjetitelj na profilu i vidi: gotov,
    neskriven medij tog pokojnika i odobrena, neskrivena poruka. Sve ostalo je 404,
    da se kroz formu ne može doznati postoji li neki medij ili poruka.
    """
    medij_id, poruka_id = upit.get("medij"), upit.get("poruka")
    if medij_id and poruka_id:
        raise Http404
    if medij_id:
        medij = get_object_or_404(
            pokojnik.mediji, pk=_id_iz_adrese(medij_id), status=Medij.Status.GOTOV, skriven=False
        )
        return medij, None
    if poruka_id:
        poruka = get_object_or_404(
            pokojnik.poruke,
            pk=_id_iz_adrese(poruka_id),
            status=PorukaSjecanja.Status.ODOBRENA,
            skrivena=False,
        )
        return None, poruka
    return None, None


def _obavijesti_nas(request, prijava) -> None:
    """E-mail na PRIJAVE_EMAIL s linkom na prijavu u adminu. Greška ne ruši zahtjev."""
    if not settings.PRIJAVE_EMAIL:
        log.warning("PRIJAVE_EMAIL nije postavljen: prijava %s je samo u adminu.", prijava.pk)
        return
    tekst = render_to_string(
        "emailovi/nova_prijava.txt",
        {
            "prijava": prijava,
            "link": request.build_absolute_uri(
                reverse("admin:knjiga_prijavasadrzaja_change", args=[prijava.pk])
            ),
        },
    )
    try:
        send_mail(_("Nova prijava sadržaja"), tekst, None, [settings.PRIJAVE_EMAIL])
    except Exception:
        log.exception("Slanje obavijesti o prijavi sadržaja nije uspjelo.")


# Bez pristupa ovdje stiže i lozinka sa zaključanog ekrana: ne ispisuje se u izvještajima o greškama.
@sensitive_post_parameters("lozinka")
@never_cache
def prijava(request, kod, pokojnik_id):
    """Forma „Prijavi” za profil, sliku, video ili poruku u knjizi sjećanja."""
    grob = get_object_or_404(AKTIVIRANI_GROBOVI, plocica__kod=kod)
    # Kao i profil: bez pristupa zaključani ekran, i to prije traženja pokojnika.
    if not ima_pristup(request, grob):
        return zakljucani_ekran(request, grob, kod)
    pokojnik = get_object_or_404(grob.pokojnici, pk=pokojnik_id)
    medij, poruka = _prijavljeni_sadrzaj(pokojnik, request.GET)

    forma = PrijavaForm(request.POST or None)
    status = 200
    if request.method == "POST":
        vrsta = NeuspjeliPokusaj.Vrsta.PRIJAVA_SADRZAJA
        ip = ip_posjetitelja(request)
        minuta = je_zakljucano(vrsta, grob.pk, ip)
        if minuta:
            return odgovor_blokade(request, minuta)
        if forma.is_valid():
            zabiljezi_neuspjeh(vrsta, grob.pk, ip)  # bilježi poslanu prijavu
            if not forma.je_robot():
                nova = PrijavaSadrzaja.objects.create(
                    pokojnik=pokojnik,
                    medij=medij,
                    poruka=poruka,
                    razlog=forma.cleaned_data["razlog"],
                    opis=forma.cleaned_data["opis"],
                    email_prijavitelja=forma.cleaned_data["email_prijavitelja"],
                )
                _obavijesti_nas(request, nova)
            return redirect("knjiga:prijava_poslana", kod=kod, pokojnik_id=pokojnik.pk)
        status = 400

    url_forme = reverse("knjiga:prijava", kwargs={"kod": kod, "pokojnik_id": pokojnik.pk})
    if medij:
        url_forme += f"?medij={medij.pk}"
    elif poruka:
        url_forme += f"?poruka={poruka.pk}"
    kontekst = {
        "kod": kod,
        "pokojnik": pokojnik,
        "medij": medij,
        "poruka": poruka,
        "forma": forma,
        "url_forme": url_forme,
    }
    return render(request, "javno/prijava.html", kontekst, status=status)


@sensitive_post_parameters("lozinka")
@never_cache
def prijava_poslana(request, kod, pokojnik_id):
    grob = get_object_or_404(AKTIVIRANI_GROBOVI, plocica__kod=kod)
    if not ima_pristup(request, grob):
        return zakljucani_ekran(request, grob, kod)
    pokojnik = get_object_or_404(grob.pokojnici, pk=pokojnik_id)
    return render(request, "javno/prijava_poslana.html", {"kod": kod, "pokojnik": pokojnik})
