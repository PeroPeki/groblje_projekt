"""Provjera zdravlja za hosting (P-42): GET /zdravlje/ vraća 200 ako baza odgovara.

Render šalje provjeru preko HTTP-a i čeka odgovor 2xx ili 3xx. Međusloj stoji ispred
SecurityMiddlewarea, pa ova adresa nije preusmjerena na HTTPS i ne ovisi o zaglavlju
Host; da je preusmjerena, provjera bi prošla i kad aplikacija ne radi. Odgovor ne
otkriva ništa osim „ok” ili „greška”.
"""

import logging

from django.db import connection
from django.http import HttpResponse

log = logging.getLogger(__name__)

PUTANJA = "/zdravlje/"


def baza_odgovara() -> bool:
    try:
        with connection.cursor() as kursor:
            kursor.execute("SELECT 1")
            return kursor.fetchone() == (1,)
    except Exception:
        log.exception("Provjera zdravlja: baza ne odgovara.")
        return False


class ZdravljeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info != PUTANJA:
            return self.get_response(request)
        if request.method not in ("GET", "HEAD"):
            odgovor = HttpResponse(status=405, content_type="text/plain; charset=utf-8")
            odgovor["Allow"] = "GET, HEAD"
        elif baza_odgovara():
            odgovor = HttpResponse("ok", content_type="text/plain; charset=utf-8")
        else:
            odgovor = HttpResponse("greška", status=503, content_type="text/plain; charset=utf-8")
        odgovor["Cache-Control"] = "no-store"
        return odgovor
