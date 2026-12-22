"""Stranica /demo/ i gumbi za ulaz u demo bez e-maila.

Sve ovdje postoji samo uz DEMO_ULAZ=True; inače je odgovor 404.
"""

from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from partneri.views import adresa_nakon_prijave
from pristup.models import NeuspjeliPokusaj
from pristup.ogranicenja import ip_posjetitelja, je_zakljucano, odgovor_blokade, zabiljezi_neuspjeh

from . import racuni


def demo_ukljucen(view):
    @wraps(view)
    def omot(request, *args, **kwargs):
        if not settings.DEMO_ULAZ:
            raise Http404
        return view(request, *args, **kwargs)

    return omot


@demo_ukljucen
@never_cache
def ulaz(request):
    grob = racuni.glavni_grob()
    kontekst = {
        "grob": grob,
        "kod_groba": grob.plocica.kod if grob else "",
        "lozinka": racuni.lozinka_za_prikaz(grob),
        "neaktivirana": racuni.neaktivirana_za_prikaz(),
        "demo_pripremljen": grob is not None,
    }
    return render(request, "demo_ulaz/ulaz.html", kontekst)


def _udji(request, uloga):
    """Prijavljuje isključivo demo račun za zadanu ulogu. Uloga dolazi iz adrese
    (dvije fiksne rute), a račun se traži po demo oznaci, nikad po ID-u iz zahtjeva."""
    vrsta = NeuspjeliPokusaj.Vrsta.DEMO_ULAZ
    ip = ip_posjetitelja(request)
    minuta = je_zakljucano(vrsta, uloga, ip)
    if minuta:
        return odgovor_blokade(request, minuta)
    zabiljezi_neuspjeh(vrsta, uloga, ip)  # ovdje bilježi svaki ulaz, ne neuspjeh

    korisnik = racuni.demo_racun(uloga)
    if korisnik is None:
        messages.error(request, _("Demo trenutačno nije pripremljen. Pokušajte malo kasnije."))
        return redirect("demo_ulaz:ulaz")
    login(request, korisnik, backend="django.contrib.auth.backends.ModelBackend")
    # Kratka prijava: demo račun dijele svi posjetitelji demoa.
    request.session.set_expiry(settings.DEMO_PRIJAVA_SEKUNDI)
    return redirect(adresa_nakon_prijave(korisnik))


@demo_ukljucen
@require_POST
def udji_vlasnik(request):
    return _udji(request, racuni.VLASNIK)


@demo_ukljucen
@require_POST
def udji_partner(request):
    return _udji(request, racuni.PARTNER)
