"""Upload iz preglednika izravno u R2 (P-28).

1. `priprema`: provjeri vrstu, veličinu i kvotu, stvori Medij („čeka upload”)
   i vrati potpisani PUT link.
2. Preglednik pošalje datoteku na taj link (u R2 ili lokalni prijem).
3. `poslano`: provjeri stvarnu veličinu (head_object), postavi „u obradi” i
   pokreni pozadinsku obradu.

Pozivaju ih vlasnički pogledi i čarobnjak; oni prije toga provjere dozvolu i
predaju `grob`. Medij i pokojnik uvijek se traže unutar tog groba.
"""

import json
import logging
import tempfile

from django.core.files import File
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Max
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django_q.tasks import async_task

from jezgra.models import Grob

from . import pohrana
from .kvote import MIME_VRSTE, GreskaUploada, odredi_mime, provjeri_kvotu, provjeri_velicinu
from .models import Medij

log = logging.getLogger(__name__)

NAJVECI_ZAHTJEV_PRIPREME = 4096  # JSON s četiri polja


def _greska(poruka, status=400):
    return JsonResponse({"greska": str(poruka)}, status=status)


def priprema(request, grob, poslano_url):
    """`poslano_url(medij)` daje adresu na koju preglednik javlja kraj slanja."""
    if len(request.body) > NAJVECI_ZAHTJEV_PRIPREME:
        return _greska(_("Slanje nije uspjelo. Osvježite stranicu i pokušajte ponovno."))
    try:
        podaci = json.loads(request.body)
        if not isinstance(podaci, dict):
            raise ValueError
        pokojnik_id = int(podaci.get("pokojnik_id"))
    except (ValueError, TypeError):
        return _greska(_("Slanje nije uspjelo. Osvježite stranicu i pokušajte ponovno."))
    pokojnik = get_object_or_404(grob.pokojnici, pk=pokojnik_id)
    naziv = str(podaci.get("naziv", ""))[:255]

    try:
        mime = odredi_mime(str(podaci.get("vrsta", "")), naziv)
        vrsta = MIME_VRSTE[mime]
        velicina = provjeri_velicinu(vrsta, podaci.get("velicina"))
        with transaction.atomic():
            # Zaključan red groba: istovremeni zahtjevi za isti grob čekaju jedan drugoga,
            # pa ne mogu zajedno prijeći kvotu.
            Grob.objects.select_for_update().get(pk=grob.pk)
            provjeri_kvotu(grob, vrsta, velicina)
            zadnji = pokojnik.mediji.aggregate(najveci=Max("redoslijed"))["najveci"] or 0
            medij = Medij.objects.create(
                redoslijed=zadnji + 1,
                pokojnik=pokojnik,
                vrsta=vrsta,
                status=Medij.Status.CEKA_UPLOAD,
                kljuc_izvornika=pohrana.kljuc_izvornika(grob.pk),
                velicina_bajtova=velicina,
            )
        url = pohrana.potpisani_put(medij, mime)
    except GreskaUploada as greska:
        return _greska(greska)
    except Exception:
        log.exception("Priprema uploada nije uspjela.")
        return _greska(_("Slanje trenutačno nije moguće. Pokušajte kasnije."), status=503)

    return JsonResponse(
        {
            "id": medij.pk,
            "url": url,
            "metoda": "PUT",
            "zaglavlja": {"Content-Type": mime},
            "poslano_url": poslano_url(medij),
        }
    )


def poslano(request, grob, medij_id):
    with transaction.atomic():
        medij = get_object_or_404(
            Medij.objects.select_for_update(of=("self",)), pk=medij_id, pokojnik__grob=grob
        )
        if medij.status != Medij.Status.CEKA_UPLOAD:
            # Ponovljena potvrda (npr. dvostruki dodir) ne pokreće obradu dvaput.
            return JsonResponse({"id": medij.pk, "status": medij.status})
        stvarna = pohrana.velicina_izvornika(medij.kljuc_izvornika)
        if stvarna is None:
            return _greska(_("Datoteka nije stigla. Pošaljite je ponovno."))
        if stvarna != medij.velicina_bajtova:
            pohrana.obrisi(medij.kljuc_izvornika)
            medij.status = Medij.Status.GRESKA
            medij.poruka_greske = _("Poslana datoteka ne odgovara prijavljenoj. Pošaljite je ponovno.")
            medij.save(update_fields=["status", "poruka_greske"])
            return _greska(medij.poruka_greske)
        medij.status = Medij.Status.U_OBRADI
        medij.save(update_fields=["status"])
        # Tek nakon commita, da radni proces ne uzme medij koji još nije spremljen.
        transaction.on_commit(lambda: async_task("mediji.zadaci.obradi", medij.pk))
    return JsonResponse({"id": medij.pk, "status": medij.status})


@csrf_exempt  # kao i R2: dozvolu daje potpisani token, a ne kolačić
def lokalni_prijem(request, medij_id, token):
    """Zamjena za R2 u razvoju: prima PUT na potpisani link (samo DEBUG, bez R2)."""
    if not pohrana.lokalni_pogledi_dopusteni():
        raise Http404
    if request.method != "PUT":
        return HttpResponse(status=405, headers={"Allow": "PUT"})
    podaci = pohrana.procitaj_token_prijema(token, medij_id)
    if podaci is None:
        return HttpResponse(status=403)
    medij = Medij.objects.filter(
        pk=medij_id, status=Medij.Status.CEKA_UPLOAD, kljuc_izvornika=podaci["k"]
    ).first()
    if medij is None:
        return HttpResponse(status=403)
    # Kao u R2: vrsta i veličina moraju biti točno one potpisane.
    if request.content_type != podaci["t"] or request.META.get("CONTENT_LENGTH") != str(podaci["v"]):
        return HttpResponse(status=403)

    velicina = podaci["v"]
    with tempfile.TemporaryFile() as privremena:
        primljeno = 0
        while dio := request.read(1024 * 1024):
            primljeno += len(dio)
            if primljeno > velicina:
                return HttpResponse(status=400)
            privremena.write(dio)
        if primljeno != velicina:
            return HttpResponse(status=400)
        privremena.seek(0)
        if default_storage.exists(medij.kljuc_izvornika):
            default_storage.delete(medij.kljuc_izvornika)
        spremljeno = default_storage.save(medij.kljuc_izvornika, File(privremena))
    if spremljeno != medij.kljuc_izvornika:
        default_storage.delete(spremljeno)
        return HttpResponse(status=409)
    return HttpResponse(status=200)
