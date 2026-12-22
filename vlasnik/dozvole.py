"""Tko smije u vlasnički dio jednog groba."""

import logging
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, resolve_url
from django.utils import timezone
from django.views.decorators.cache import never_cache

from jezgra.models import Grob

log = logging.getLogger(__name__)


def na_prijavu(request):
    """Neprijavljenog korisnika šalje na prijavu.

    HTMX bi obično preusmjeravanje slijedio sam i stranicu za prijavu ugurao u
    dio stranice koji je trebao zamijeniti. Zaglavlje HX-Redirect mu kaže da
    umjesto toga otvori prijavu kao cijelu stranicu.
    """
    if request.htmx:
        return HttpResponse(status=204, headers={"HX-Redirect": resolve_url("vlasnik:prijava")})
    return redirect_to_login(request.get_full_path(), resolve_url("vlasnik:prijava"))


def vlasnik_groba(view):
    """Pogled dobiva `grob` umjesto koda iz adrese.

    Prolazi samo kontakt za prijavu tog groba (ili superuser, za uslugu
    postavljanja sadržaja). Svi ostali dobivaju 404, a ne 403: tako se ne
    otkriva postoji li grob s tim kodom. Odgovori se ne spremaju u
    predmemoriju preglednika, da nakon odjave ne ostanu vidljivi tipkom „natrag”.
    """

    @never_cache
    @wraps(view)
    def omot(request, kod, *args, **kwargs):
        korisnik = request.user
        if not korisnik.is_authenticated:
            return na_prijavu(request)
        grob = get_object_or_404(Grob.objects.select_related("plocica", "partner"), plocica__kod=kod)
        if not (korisnik.is_superuser or grob.kontakt_za_prijavu_id == korisnik.pk):
            raise Http404
        if grob.kontakt_za_prijavu_id != korisnik.pk:
            zabiljezi_ulaz_administratora(request, korisnik, grob)
        return view(request, grob, *args, **kwargs)

    return omot


def zabiljezi_ulaz_administratora(request, korisnik, grob):
    """Svaki ulaz administratora u tuđi grob ostaje u logu (P-35).

    Razina WARNING, da se zapis vidi i bez posebne postavke LOGGING. Vrijeme je
    u samoj poruci, jer zadani ispis loga nema vremena.
    """
    log.warning(
        "Administrator %s (id %s) u vlasničkom dijelu tuđeg groba %s (id %s): %s %s u %s",
        korisnik.get_username(),
        korisnik.pk,
        grob.plocica.kod,
        grob.pk,
        request.method,
        request.path,
        timezone.now().isoformat(timespec="seconds"),
    )
