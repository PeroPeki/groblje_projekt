"""Pozadinski zadaci (django-q2, P-27). Izvodi ih radni proces `qcluster`.

Zadaci su obične funkcije, pa se u testovima i naredbama mogu pozvati i izravno.
"""

import logging
from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

log = logging.getLogger(__name__)


def proba(grob_id):
    """Probni zadatak: samo upiše zapis u log (provjera da qcluster radi)."""
    log.info("Probni zadatak izvršen za grob %s.", grob_id)
    return f"proba {grob_id}"


def ocisti_pokusaje():
    """Dnevni raspored: stari neuspjeli pokušaji (P-13)."""
    call_command("ocisti_pokusaje")


def ocisti_nedovrsene():
    """Dnevni raspored: mediji koji su čekali upload dulje od 24 sata (P-28).

    Brisanje ide kroz model, pa signal briše i eventualno poslani dio datoteke.
    """
    from .models import Medij

    granica = timezone.now() - timedelta(hours=24)
    stari = Medij.objects.filter(status=Medij.Status.CEKA_UPLOAD, stvoreno__lt=granica)
    broj = 0
    for medij in stari.iterator():
        medij.delete()
        broj += 1
    log.info("Obrisano nedovršenih uploada: %s", broj)
    return broj


def obradi(medij_id):
    """Obrada poslane slike ili videa (P-29, P-30)."""
    from .obrada import obradi_medij

    return obradi_medij(medij_id)
