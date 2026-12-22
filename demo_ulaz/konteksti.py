"""Kontekst za base.html: traka „Ovo je demo” kad je prijavljen demo račun."""

from .racuni import je_demo_korisnik


def demo_traka(request):
    korisnik = getattr(request, "user", None)
    return {"demo_traka": korisnik is not None and je_demo_korisnik(korisnik)}
