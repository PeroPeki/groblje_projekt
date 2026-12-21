"""Vlasnički pogledi za medije (P-28, P-31). Adrese su u vlasnik/urls.py.

Sve prolazi kroz vlasnik_groba (tuđi grob = 404), a medij i pokojnik traže se
samo unutar groba iz dekoratora, nikad samo po ID-u iz adrese.
"""

from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from vlasnik.dozvole import vlasnik_groba

from . import upload
from .kvote import iskoristenost
from .models import Medij


def _pokojnik(grob, pokojnik_id):
    return get_object_or_404(grob.pokojnici, pk=pokojnik_id)


def _medij(grob, medij_id):
    return get_object_or_404(
        Medij.objects.select_related("pokojnik"), pk=medij_id, pokojnik__grob=grob
    )


def kontekst_popisa(grob, pokojnik):
    mediji = list(pokojnik.mediji.all())
    return {
        "grob": grob,
        "kod": grob.plocica.kod,
        "pokojnik": pokojnik,
        "mediji": mediji,
        "ima_u_obradi": any(
            m.status in (Medij.Status.CEKA_UPLOAD, Medij.Status.U_OBRADI) for m in mediji
        ),
        "iskoristenost": iskoristenost(grob),
    }


@vlasnik_groba
def popis(request, grob, pokojnik_id):
    """Mediji jednog pokojnika. HTMX svakih 5 s osvježava samo popis."""
    kontekst = kontekst_popisa(grob, _pokojnik(grob, pokojnik_id))
    if request.htmx:
        return render(request, "vlasnik/_mediji.html", kontekst)
    return render(request, "vlasnik/mediji.html", kontekst)


@vlasnik_groba
@require_POST
def priprema(request, grob):
    kod = grob.plocica.kod
    return upload.priprema(
        request,
        grob,
        lambda medij: reverse("vlasnik:medij_poslano", kwargs={"kod": kod, "medij_id": medij.pk}),
    )


@vlasnik_groba
@require_POST
def poslano(request, grob, medij_id):
    return upload.poslano(request, grob, medij_id)
