"""Postavke gunicorna (P-41). gunicorn ih sam učitava iz radne mape (/app u slici)."""

import os
import sys
from pathlib import Path

from gunicorn.glogging import Logger

# Da se config.dnevnik može uvesti i kad se gunicorn pokrene iz drugog okruženja.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config.dnevnik import skrati_putanju  # noqa: E402

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
timeout = 60  # upload ide izravno u R2, pa nijedan zahtjev ne bi smio trajati dulje
# Upravljanje gunicornom preko socketa ne koristimo (i proces nema kućnu mapu za njega).
control_socket_disable = True

# Zapis zahtjeva ide u izlaz (hosting ga sprema). Bez IP adrese, upita, Referer
# zaglavlja i kolačića; putanja je skraćena (config/dnevnik.py).
accesslog = "-"
access_log_format = '%(t)s "%(m)s %(U)s" %(s)s %(B)s %(M)sms'


class ZapisBezTokena(Logger):
    """Pri zapisu zahtjeva dostupni su samo sigurni podaci, čak i ako netko
    promijeni access_log_format i doda npr. %(r)s ili %(f)s."""

    SIGURNI = ("t", "m", "s", "B", "b", "M", "D", "L", "T", "H", "p")

    def atoms(self, resp, req, environ, request_time):
        svi = super().atoms(resp, req, environ, request_time)
        atomi = {k: svi[k] for k in self.SIGURNI}
        atomi["U"] = skrati_putanju(svi.get("U"))
        return atomi


logger_class = ZapisBezTokena
