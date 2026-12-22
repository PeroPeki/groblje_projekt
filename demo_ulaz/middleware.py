"""Zaštita javnog demoa (DEMO_ULAZ=True).

Demo vlasnika dijele svi posjetitelji, pa u demo grobovima (partner s oznakom
DEMO, uključujući grobove koje su posjetitelji sami aktivirali na demo pločicama)
nije dopušteno ono što bi omogućilo neprimjeren sadržaj, slanje e-mailova na tuđe
adrese ili bi pokvarilo demo sljedećem posjetitelju. Tekst se smije uređivati, a
poruke odobravati; sve se ionako vraća svako jutro (demo_ulaz.zadaci).

Provjera je ovdje, a ne u pogledima, da se kod vlasničkog dijela i medija ne mijenja.
"""

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, resolve_url
from django.utils.translation import gettext_lazy as _

from mediji.models import Medij

from .racuni import je_demo_grob

UPLOAD = _("U demou nije moguće dodavati slike i video.")
EMAIL = _("U demou nije moguće slati e-mailove. Zahtjev ostaje na čekanju.")
POSTAVKA = _("U demou nije moguće mijenjati naziv groba, lozinku, javni prikaz ni obiteljski link, ni odjavljivati uređaje.")
BRISANJE = _("U demou nije moguće brisati pokojnike ni slike i video.")

# naziv rute: poruka. Upload odgovara JSON-om (static/js/upload.js prikazuje polje „greska”).
ZAKLJUCANO = {
    "vlasnik:mediji_priprema": UPLOAD,
    "vlasnik:medij_poslano": UPLOAD,
    "mediji:carobnjak_priprema": UPLOAD,
    "mediji:carobnjak_poslano": UPLOAD,
    "vlasnik:zahtjev_odobri": EMAIL,
    # Naziv: po njemu napuni_demo grobu vraća isti kod pločice (ispisani QR kodovi).
    "vlasnik:postavke_naziv": POSTAVKA,
    "vlasnik:postavke_lozinka": POSTAVKA,
    "vlasnik:odjavi_uredjaje": POSTAVKA,
    "vlasnik:javni_prikaz": POSTAVKA,
    "vlasnik:ponisti_obiteljski_link": POSTAVKA,
    "vlasnik:pokojnik_obrisi": BRISANJE,
    "vlasnik:medij_obrisi": BRISANJE,
}


def _natrag(naziv, kwargs):
    """Stranica vlasničkog dijela na kojoj se poruka prikazuje."""
    kod = kwargs["kod"]
    if naziv == "vlasnik:zahtjev_odobri":
        return resolve_url("vlasnik:zahtjevi", kod=kod)
    if naziv == "vlasnik:pokojnik_obrisi":
        return resolve_url("vlasnik:pokojnik", kod=kod, pokojnik_id=kwargs["pokojnik_id"])
    if naziv == "vlasnik:medij_obrisi":
        # Medij se traži kroz grob iz adrese, kao u pogledima.
        pokojnik_id = (
            Medij.objects.filter(pk=kwargs["medij_id"], pokojnik__grob__plocica__kod=kod)
            .values_list("pokojnik_id", flat=True)
            .first()
        )
        if pokojnik_id:
            return resolve_url("vlasnik:mediji", kod=kod, pokojnik_id=pokojnik_id)
        return resolve_url("vlasnik:grob", kod=kod)
    return resolve_url("vlasnik:postavke", kod=kod)


class DemoZastitaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not settings.DEMO_ULAZ:
            return None
        naziv = getattr(request.resolver_match, "view_name", None)
        poruka = ZAKLJUCANO.get(naziv)
        if poruka is None or "kod" not in view_kwargs:
            return None
        if naziv.startswith("vlasnik:") and not request.user.is_authenticated:
            return None  # pogled sam šalje na prijavu, kao za svaki drugi grob
        if not je_demo_grob(view_kwargs["kod"]):
            return None
        if poruka is UPLOAD:
            return JsonResponse({"greska": str(poruka)}, status=403)
        messages.error(request, poruka)
        adresa = _natrag(naziv, view_kwargs)
        if getattr(request, "htmx", False):
            # HTMX ne umeće odgovore 4xx: preusmjeri cijelu stranicu, gdje se vidi poruka.
            return HttpResponse(status=200, headers={"HX-Redirect": adresa})
        return redirect(adresa)
