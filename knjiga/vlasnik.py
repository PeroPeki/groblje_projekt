"""Vlasnički dio knjige sjećanja: odobravanje, odbijanje i uklanjanje poruka (P-33).

URL-ovi su u vlasnik/urls.py (pod /vlasnik/<KOD>/knjiga/), a svaki pogled
prolazi kroz vlasnik_groba. Poruka se uvijek traži preko groba iz dekoratora.
Poruke koje smo sakrili nakon prijave (skrivena=True) vlasnik ne vidi i ne
može ih vratiti (CLAUDE.md, pravilo 6).
"""

from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from vlasnik.dozvole import vlasnik_groba

from .models import PorukaSjecanja

Status = PorukaSjecanja.Status

# radnja: (iz kojeg statusa smije, u koji status)
PRIJELAZI = {
    "odobri": (Status.NA_CEKANJU, Status.ODOBRENA),
    "odbij": (Status.NA_CEKANJU, Status.ODBIJENA),
    "ukloni": (Status.ODOBRENA, Status.ODBIJENA),
}


def _poruke_groba(grob):
    return PorukaSjecanja.objects.filter(pokojnik__grob=grob, skrivena=False).select_related("pokojnik")


@vlasnik_groba
def knjiga(request, grob):
    poruke = _poruke_groba(grob)
    kontekst = {
        "grob": grob,
        "kod": grob.plocica.kod,
        "na_cekanju": poruke.filter(status=Status.NA_CEKANJU).order_by("stvoreno", "pk"),
        "odobrene": poruke.filter(status=Status.ODOBRENA).order_by("-stvoreno", "-pk"),
        "vise_pokojnika": grob.pokojnici.count() > 1,
    }
    return render(request, "vlasnik/knjiga.html", kontekst)


def _odluci(request, grob, poruka_id, radnja):
    iz, u = PRIJELAZI[radnja]
    poruka = get_object_or_404(_poruke_groba(grob), pk=poruka_id)
    # Ponovljeni klik (ili stari zaslon) ne mijenja poruku koja više nije u očekivanom stanju.
    if poruka.status == iz:
        poruka.status = u
        poruka.odluceno_u = timezone.now()
        poruka.save(update_fields=["status", "odluceno_u"])
    if request.htmx:
        kontekst = {
            "poruka": poruka,
            "kod": grob.plocica.kod,
            "vise_pokojnika": grob.pokojnici.count() > 1,
        }
        return render(request, "vlasnik/_poruka_redak.html", kontekst)
    return redirect("vlasnik:knjiga", kod=grob.plocica.kod)


@vlasnik_groba
@require_POST
def poruka_odobri(request, grob, poruka_id):
    return _odluci(request, grob, poruka_id, "odobri")


@vlasnik_groba
@require_POST
def poruka_odbij(request, grob, poruka_id):
    return _odluci(request, grob, poruka_id, "odbij")


@vlasnik_groba
@require_POST
def poruka_ukloni(request, grob, poruka_id):
    return _odluci(request, grob, poruka_id, "ukloni")
