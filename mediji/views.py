"""Pogledi medija koji nisu dio vlasničkog ni javnog dijela."""

import mimetypes
import re

from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponse
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from aktivacija.views import nastavak_aktivacije

from . import pohrana, upload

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


# --- Upload iz čarobnjaka (korak 4) -------------------------------------------------
# Korak 4 smije otvoriti i osoba koja nije prijavljena, ali je upravo aktivirala
# grob (oznaka u sesiji, 60 minuta). Vlasnički URL-ovi traže prijavu, pa čarobnjak
# ima svoja dva pogleda s ISTOM dozvolom kao i sam korak 4 (nastavak_aktivacije):
# tko ne smije na korak 4, dobiva 404 i ovdje.


@nastavak_aktivacije
@require_POST
def carobnjak_priprema(request, grob):
    kod = grob.plocica.kod
    return upload.priprema(
        request,
        grob,
        lambda medij: reverse("mediji:carobnjak_poslano", kwargs={"kod": kod, "medij_id": medij.pk}),
    )


@nastavak_aktivacije
@require_POST
def carobnjak_poslano(request, grob, medij_id):
    return upload.poslano(request, grob, medij_id)
