"""Pogledi medija koji nisu dio vlasničkog ni javnog dijela."""

import mimetypes
import re

from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponse
from django.views.decorators.http import require_GET

from . import pohrana

RASPON = re.compile(r"^bytes=(\d+)-(\d*)$")


@require_GET
def lokalna_datoteka(request, potpis):
    """Zamjena za potpisani R2 link u razvoju: provjerava potpis i rok (1 sat).

    Podržava zaglavlje Range, jer Safari bez njega ne reproducira video.
    """
    if not pohrana.lokalni_pogledi_dopusteni():
        raise Http404
    ime = pohrana.procitaj_lokalni_potpis(potpis)
    if not isinstance(ime, str) or not ime.startswith("grobovi/") or not default_storage.exists(ime):
        raise Http404
    vrsta = mimetypes.guess_type(ime)[0] or "application/octet-stream"
    velicina = default_storage.size(ime)
    raspon = RASPON.match(request.headers.get("Range", ""))
    if raspon:
        pocetak = int(raspon[1])
        # Najviše 8 MB po odgovoru: preglednik sam traži sljedeći dio.
        kraj = min(int(raspon[2]) if raspon[2] else velicina - 1, velicina - 1, pocetak + 8 * 1024**2 - 1)
        if pocetak > kraj:
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{velicina}"})
        with default_storage.open(ime, "rb") as datoteka:
            datoteka.seek(pocetak)
            dio = datoteka.read(kraj - pocetak + 1)
        odgovor = HttpResponse(dio, status=206, content_type=vrsta)
        odgovor["Content-Range"] = f"bytes {pocetak}-{kraj}/{velicina}"
    else:
        odgovor = FileResponse(default_storage.open(ime, "rb"), content_type=vrsta)
    odgovor["Accept-Ranges"] = "bytes"
    odgovor["Cache-Control"] = "private, max-age=3600"
    return odgovor
