"""Pozadinski zadaci jezgre (django-q2, P-27). Izvodi ih radni proces `qcluster`."""

import logging

log = logging.getLogger(__name__)


def izvezi(izvoz_id):
    """Izvoz groba u ZIP (P-36), pokreće ga akcija u adminu."""
    from .izvoz import izradi_izvoz

    return izradi_izvoz(izvoz_id)


def obrisi_stare_izvoze():
    """Dnevni raspored: izvozi stariji od 7 dana (P-36)."""
    from .izvoz import obrisi_stare

    broj = obrisi_stare()
    log.info("Obrisano starih izvoza: %s", broj)
    return broj
