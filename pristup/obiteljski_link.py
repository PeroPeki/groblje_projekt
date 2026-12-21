"""Obiteljski link: ulaz u grob bez lozinke za rođake na daljinu (odluka 5, P-23)."""

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from jezgra.models import Grob

from .models import ObiteljskiLink


def _zakljucaj_grob(grob) -> None:
    # Dva istovremena zahtjeva (npr. dvije otvorene kartice s postavkama) inače bi
    # mogla stvoriti dva aktivna linka; ograničenje u bazi bi drugi odbilo greškom.
    Grob.objects.select_for_update().filter(pk=grob.pk).first()


def aktivni_link(grob) -> ObiteljskiLink:
    """Trenutačni link groba. Prvi se stvara pri prvom otvaranju postavki."""
    link = grob.obiteljski_linkovi.filter(aktivan=True).first()
    if link is not None:
        return link
    with transaction.atomic():
        _zakljucaj_grob(grob)
        link = grob.obiteljski_linkovi.filter(aktivan=True).first()
        return link or ObiteljskiLink.objects.create(grob=grob)


def ponisti_i_napravi_novi(grob) -> ObiteljskiLink:
    """Stari link prestaje vrijediti odmah, i za uređaje koji su njime već ušli
    (kolačić pristupa sadrži ID linka, a ima_pristup provjerava je li aktivan)."""
    with transaction.atomic():
        _zakljucaj_grob(grob)
        grob.obiteljski_linkovi.filter(aktivan=True).update(aktivan=False, ponisteno_u=timezone.now())
        return ObiteljskiLink.objects.create(grob=grob)


def adresa_linka(request, grob, link) -> str:
    putanja = reverse("pristup:obiteljski_link", kwargs={"kod": grob.plocica.kod, "token": link.token})
    return request.build_absolute_uri(putanja)
