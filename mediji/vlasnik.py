"""Vlasnički pogledi za medije (P-28, P-31). Adrese su u vlasnik/urls.py.

Sve prolazi kroz vlasnik_groba (tuđi grob = 404), a medij i pokojnik traže se
samo unutar groba iz dekoratora, nikad samo po ID-u iz adrese.
"""

from django import forms
from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_http_methods, require_POST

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


U_OBRADI = (Medij.Status.CEKA_UPLOAD, Medij.Status.U_OBRADI)


def kontekst_popisa(grob, pokojnik):
    mediji = list(pokojnik.mediji.all())
    return {
        "grob": grob,
        "kod": grob.plocica.kod,
        "pokojnik": pokojnik,
        "mediji": mediji,
        "ima_u_obradi": any(m.status in U_OBRADI for m in mediji),
        "iskoristenost": iskoristenost(grob),
    }


@vlasnik_groba
def popis(request, grob, pokojnik_id):
    """Mediji jednog pokojnika. HTMX ga osvježava nakon svakog slanja (medij-poslan)."""
    kontekst = kontekst_popisa(grob, _pokojnik(grob, pokojnik_id))
    if request.htmx:
        return render(request, "vlasnik/_mediji.html", kontekst)
    return render(request, "vlasnik/mediji.html", kontekst)


@vlasnik_groba
def redak(request, grob, medij_id):
    """Jedan redak medija u obradi; HTMX ga traži svakih 5 s dok obrada traje.

    Osvježava se samo taj redak, a ne cijeli popis, da se ne izbriše opis koji
    vlasnik upravo piše u drugom retku. Kad obrada završi, odgovor uz redak nosi
    i novu traku iskorištenosti i kratku obavijest za čitače zaslona (hx-swap-oob).
    """
    medij = Medij.objects.select_related("pokojnik").filter(pk=medij_id, pokojnik__grob=grob).first()
    if not request.htmx:
        # Otvoreno izravno u pregledniku: cijela stranica s popisom medija tog pokojnika.
        if medij is None:
            raise Http404
        return render(request, "vlasnik/mediji.html", kontekst_popisa(grob, medij.pokojnik))
    if medij is None:
        # Obrisan u međuvremenu (npr. u drugoj kartici): 286 HTMX-u kaže da prestane
        # osvježavati, a prazan odgovor uklanja redak. Isto i za medij drugog groba.
        return HttpResponse(status=286)
    kontekst = {"kod": grob.plocica.kod, "medij": medij, "osvjezeno": medij.status not in U_OBRADI}
    if kontekst["osvjezeno"]:
        kontekst["iskoristenost"] = iskoristenost(grob)
    return render(request, "vlasnik/_medij_redak.html", kontekst)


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


# --- Uređivanje i brisanje (P-31) ---------------------------------------------------


def _natrag_na_popis(request, grob, medij):
    """HTMX dobiva novi popis, a obična forma preusmjeravanje (radi i bez JavaScripta)."""
    if request.htmx:
        return render(request, "vlasnik/_mediji.html", kontekst_popisa(grob, medij.pokojnik))
    return redirect("vlasnik:mediji", kod=grob.plocica.kod, pokojnik_id=medij.pokojnik_id)


class OpisForm(forms.Form):
    opis = forms.CharField(label=gettext_lazy("Opis"), max_length=500, required=False)


@vlasnik_groba
@require_POST
def opis(request, grob, medij_id):
    medij = _medij(grob, medij_id)
    forma = OpisForm(request.POST)
    if forma.is_valid():
        medij.opis = forma.cleaned_data["opis"].strip()
        medij.save(update_fields=["opis"])
        if not request.htmx:
            messages.success(request, _("Opis je spremljen."))
    elif not request.htmx:
        messages.error(request, _("Opis može imati najviše 500 znakova."))
    if request.htmx:
        # Greška forme za HTMX ide sa statusom 200, inače je HTMX ne bi prikazao.
        kontekst = {"kod": grob.plocica.kod, "medij": medij, "forma_opisa": forma, "spremljeno": forma.is_valid()}
        return render(request, "vlasnik/_medij_redak.html", kontekst)
    return redirect("vlasnik:mediji", kod=grob.plocica.kod, pokojnik_id=medij.pokojnik_id)


@vlasnik_groba
@require_POST
def pomakni(request, grob, medij_id):
    """Zamijeni mjesto sa susjedom iznad ili ispod i prenumeriraj sve medije pokojnika."""
    medij = _medij(grob, medij_id)
    smjer = request.POST.get("smjer")
    with transaction.atomic():
        poredak = list(medij.pokojnik.mediji.select_for_update().order_by("redoslijed", "id"))
        indeks = next(i for i, m in enumerate(poredak) if m.pk == medij.pk)
        susjed = indeks - 1 if smjer == "gore" else indeks + 1
        if smjer in ("gore", "dolje") and 0 <= susjed < len(poredak):
            poredak[indeks], poredak[susjed] = poredak[susjed], poredak[indeks]
        for broj, m in enumerate(poredak, start=1):
            m.redoslijed = broj
        Medij.objects.bulk_update(poredak, ["redoslijed"])
    return _natrag_na_popis(request, grob, medij)


@vlasnik_groba
@require_POST
def profilna(request, grob, medij_id):
    medij = _medij(grob, medij_id)
    if medij.vrsta != Medij.Vrsta.SLIKA or medij.status != Medij.Status.GOTOV or medij.skriven:
        raise Http404
    medij.pokojnik.profilna_slika = medij
    medij.pokojnik.save(update_fields=["profilna_slika"])
    if not request.htmx:
        messages.success(request, _("Profilna slika je promijenjena."))
    return _natrag_na_popis(request, grob, medij)


@vlasnik_groba
@require_http_methods(["GET", "POST"])
def obrisi(request, grob, medij_id):
    """GET: potvrda. POST: brisanje medija i njegovih datoteka (signal u mediji/signali.py)."""
    medij = _medij(grob, medij_id)
    if request.method == "POST":
        pokojnik_id = medij.pokojnik_id
        je_video = medij.vrsta == Medij.Vrsta.VIDEO
        medij.delete()
        messages.success(request, _("Video je obrisan.") if je_video else _("Slika je obrisana."))
        return redirect("vlasnik:mediji", kod=grob.plocica.kod, pokojnik_id=pokojnik_id)
    return render(request, "vlasnik/medij_brisanje.html", {"grob": grob, "kod": grob.plocica.kod, "medij": medij})
