"""Javni dio knjige sjećanja: posjetitelj s pristupom grobu ostavlja poruku (P-33)."""

import logging
from datetime import timedelta

from django.core.mail import send_mail
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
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
from pristup.views import AKTIVIRANI_GROBOVI

from .forms import PorukaForm
from .models import PorukaSjecanja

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
