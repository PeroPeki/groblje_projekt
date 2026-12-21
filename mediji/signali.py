"""Brisanje medija briše i njegove datoteke u pohrani (P-31)."""

import logging

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from . import pohrana
from .models import Medij

log = logging.getLogger(__name__)


def _obrisi_sve(imena):
    for ime in imena:
        try:
            pohrana.obrisi(ime)
        except Exception:
            # Brisanje u bazi je već gotovo; zaostalu datoteku ne smijemo prešutjeti.
            log.exception("Datoteka medija nije obrisana iz pohrane: %s", ime)


@receiver(post_delete, sender=Medij)
def obrisi_datoteke(sender, instance, **kwargs):
    imena = [ime for ime in (instance.datoteka.name, instance.slicica.name, instance.kljuc_izvornika) if ime]
    # Tek nakon uspješne transakcije: ako se brisanje u bazi poništi, datoteke ostaju.
    transaction.on_commit(lambda: _obrisi_sve(imena))
