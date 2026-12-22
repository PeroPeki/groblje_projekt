"""Pozadinski zadaci vlasničkog dijela (django-q2). Izvodi ih radni proces `qcluster`."""


def posalji_link_za_prijavu(korisnik_id, adresa_potvrde):
    """Link za prijavu (sigurnosni pregled, S-5). Token nastaje tek ovdje, ne u zahtjevu."""
    from .prijava import posalji_link

    posalji_link(korisnik_id, adresa_potvrde)
