"""Dnevno vraćanje javnog demoa (django-q2). Raspored je u migraciji 0001."""

import logging

from django.conf import settings

log = logging.getLogger(__name__)


def vrati_demo():
    """Ponovno puni demo, kao naredba napuni_demo, samo uz DEMO_ULAZ=True.

    jezgra.demo.napuni briše samo partnera s oznakom DEMO i ono što visi na njemu
    (i grobove koje su posjetitelji aktivirali na demo pločicama), a kodove pločica
    zadržava. Lozinka i aktivacijski kodovi su izvedeni (jezgra.demo.demo_lozinka),
    pa stranica /demo/ i dalje pokazuje točne vrijednosti.
    """
    if not settings.DEMO_ULAZ:
        return "isključeno"
    from jezgra import demo
    from mediji.kvote import GreskaUploada

    try:
        rezultat = demo.napuni()
    except (demo.GreskaDemo, GreskaUploada) as greska:
        log.error("Dnevno vraćanje demoa nije uspjelo: %s", greska)
        return "greška"
    log.info("Demo je vraćen na početno stanje (%s medija).", rezultat.medija)
    return "vraćeno"
