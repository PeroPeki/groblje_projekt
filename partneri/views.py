"""Pregled za partnera (P-38): /partner/ za korisnika povezanog s partnerom.

Partner se uvijek uzima s prijavljenog korisnika (request.user.partner), a nikad
iz adrese, pa partner A ne može vidjeti podatke partnera B ni promjenom adrese.
Partner vidi samo pločice, datume, nazive grobova i oznake grobnih mjesta:
bez profila, imena pokojnika, lozinki i e-mailova kontakata (CLAUDE.md, pravilo 11).
"""

from functools import wraps

from django.http import Http404
from django.shortcuts import render
from django.views.decorators.cache import never_cache

from jezgra.models import Partner, Plocica
from vlasnik.dozvole import na_prijavu

from .izvjestaji import aktivacije_po_mjesecima, csv_odgovor, mjesecni_izvjestaj


def adresa_nakon_prijave(korisnik) -> str:
    """Kamo nakon prijave linkom: korisnik partnera na /partner/, ostali na /vlasnik/.

    Korisnik koji je i partner i kontakt za prijavu groba ide na /partner/, a
    odande ima link „Moji grobovi” na vlasnički dio.
    """
    return "partneri:pregled" if korisnik.partner_id else "vlasnik:popis"


def korisnik_partnera(view):
    """Pogled dobiva `partner` prijavljenog korisnika. Tko nije partner, dobiva 404."""

    @never_cache
    @wraps(view)
    def omot(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return na_prijavu(request)
        if request.user.partner_id is None:
            raise Http404
        partner = Partner.objects.get(pk=request.user.partner_id)
        return view(request, partner, *args, **kwargs)

    return omot


@korisnik_partnera
def pregled(request, partner):
    na_zalihi = Plocica.objects.filter(serija__partner=partner, status=Plocica.Status.NEAKTIVIRANA).count()
    aktivirane = Plocica.objects.filter(grob__partner=partner, status=Plocica.Status.AKTIVIRANA).count()
    kontekst = {
        "partner": partner,
        "na_zalihi": na_zalihi,
        "aktivirane": aktivirane,
        "ukupno": na_zalihi + aktivirane,
        "mjeseci": aktivacije_po_mjesecima(partner),
        "ima_grobove": request.user.grobovi.exists(),
    }
    return render(request, "partner/pregled.html", kontekst)


def _izvjestaj(partner, godina, mjesec):
    godina, mjesec = int(godina), int(mjesec)
    if not (1 <= mjesec <= 12 and 2020 <= godina <= 2100):
        raise Http404
    return mjesecni_izvjestaj(partner, godina, mjesec)


@korisnik_partnera
def izvjestaj(request, partner, godina, mjesec):
    return render(request, "partner/izvjestaj.html", {"izvjestaj": _izvjestaj(partner, godina, mjesec)})


@korisnik_partnera
def izvjestaj_csv(request, partner, godina, mjesec):
    return csv_odgovor(_izvjestaj(partner, godina, mjesec))
