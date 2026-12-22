from django.contrib import admin
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_post_parameters

from pristup.models import NeuspjeliPokusaj
from pristup.ogranicenja import ip_posjetitelja, je_zakljucano, odgovor_blokade, zabiljezi_neuspjeh


def pocetna(request):
    """Probna početna stranica: provjera da Tailwind i HTMX rade."""
    return render(request, "javno/pocetna.html")


def htmx_proba(request):
    """Vraća mali komad HTML-a koji HTMX umeće u stranicu bez osvježavanja."""
    return render(request, "javno/_htmx_proba.html")


ROBOTS_TXT = """User-agent: *
Disallow: /g/
Disallow: /vlasnik/
Disallow: /aktivacija/
Disallow: /partner/
"""


def robots_txt(request):
    """Tražilicama kaže koje dijelove ne smiju pregledavati (odluka 5)."""
    return HttpResponse(ROBOTS_TXT, content_type="text/plain; charset=utf-8")


@sensitive_post_parameters("password")
def prijava_administratora(request, extra_context=None):
    """/admin/login/ uz ograničenje pokušaja (sigurnosni pregled, S-2).

    Djangov admin sam ne ograničava pokušaje, a superuser vidi sve grobove.
    Granice su u OGRANICENJA_POKUSAJA["admin"]. Dok traje blokada, lozinka se
    uopće ne provjerava. Korisničko ime se ne sprema, nego otisak s ključem.
    """
    if request.method != "POST":
        return admin.site.login(request, extra_context)
    vrsta = NeuspjeliPokusaj.Vrsta.ADMIN
    cilj = salted_hmac("prijava-administratora", request.POST.get("username", "")[:150]).hexdigest()[:50]
    ip = ip_posjetitelja(request)
    minuta = je_zakljucano(vrsta, cilj, ip)
    if minuta:
        return odgovor_blokade(request, minuta)
    odgovor = admin.site.login(request, extra_context)
    if not (request.user.is_authenticated and request.user.is_staff):
        zabiljezi_neuspjeh(vrsta, cilj, ip)
    return odgovor
