"""Produkcijske postavke, zapisi bez tokena i stranica 404 uz DEBUG=False (P-41)."""

import datetime
import importlib.util
import logging
import os
import re
import secrets
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from config.dnevnik import BezTokena, skrati_putanju

TOKEN = secrets.token_urlsafe(32)


def pokreni_manage(*argumenti, **varijable):
    """manage.py u zasebnom procesu, da se postavke učitaju s drugim varijablama."""
    okruzenje = {**os.environ, "R2_BUCKET": "", "EMAIL_HOST": "", **varijable}
    return subprocess.run(
        [sys.executable, "manage.py", *argumenti],
        cwd=settings.BASE_DIR,
        env=okruzenje,
        capture_output=True,
        text=True,
        timeout=120,
    )


PROCITAJ_POSTAVKE = (
    "from django.conf import settings as s; "
    "print(s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, "
    "s.SECURE_HSTS_SECONDS, s.SECURE_PROXY_SSL_HEADER, s.CSRF_TRUSTED_ORIGINS)"
)


class PostavkeTest(SimpleTestCase):
    def test_whitenoise_odmah_ispod_security_middlewarea(self):
        mw = settings.MIDDLEWARE
        self.assertEqual(
            mw.index("whitenoise.middleware.WhiteNoiseMiddleware"),
            mw.index("django.middleware.security.SecurityMiddleware") + 1,
        )

    def test_lokalni_razvoj_ostaje_kao_prije(self):
        rezultat = pokreni_manage(
            "shell", "--no-imports", "-c", PROCITAJ_POSTAVKE, DEBUG="True", IZA_PROXYJA="False"
        )
        self.assertEqual(rezultat.returncode, 0, rezultat.stderr)
        self.assertEqual(rezultat.stdout.strip(), "False False False 0 None []")

    def test_bez_debuga_sigurne_zadane_vrijednosti(self):
        rezultat = pokreni_manage(
            "shell", "--no-imports", "-c", PROCITAJ_POSTAVKE,
            DEBUG="False", IZA_PROXYJA="True",
            CSRF_TRUSTED_ORIGINS="https://demo.example.com",
        )
        self.assertEqual(rezultat.returncode, 0, rezultat.stderr)
        self.assertEqual(
            rezultat.stdout.strip(),
            "True True True 3600 ('HTTP_X_FORWARDED_PROTO', 'https') ['https://demo.example.com']",
        )

    def test_check_deploy_samo_prihvacena_upozorenja(self):
        # Bez R2 (mediji.W001) i bez HSTS preloada (security.W021): oba su zapisana u README.
        rezultat = pokreni_manage(
            "check", "--deploy",
            DEBUG="False",
            SECRET_KEY=secrets.token_urlsafe(50),
            ALLOWED_HOSTS="demo.example.com",
            EMAIL_HOST="smtp.example.com",
        )
        izlaz = rezultat.stdout + rezultat.stderr
        self.assertEqual(rezultat.returncode, 0, izlaz)
        self.assertEqual(set(re.findall(r"\((\w+\.[EW]\d+)\)", izlaz)), {"mediji.W001", "security.W021"})

    def test_check_deploy_trazi_pravi_email(self):
        rezultat = pokreni_manage(
            "check", "--deploy",
            DEBUG="False",
            SECRET_KEY=secrets.token_urlsafe(50),
            ALLOWED_HOSTS="demo.example.com",
        )
        self.assertNotEqual(rezultat.returncode, 0)
        self.assertIn("mail.E001", rezultat.stdout + rezultat.stderr)


@override_settings(DEBUG=False)
class Stranica404Test(SimpleTestCase):
    def test_nepostojeca_stranica_je_nas_predlozak(self):
        for adresa in ("/ovo-ne-postoji/", "/g/ABCDEF/o/kratko/", "/static/nema.css"):
            with self.subTest(adresa=adresa):
                odgovor = self.client.get(adresa)
                self.assertEqual(odgovor.status_code, 404)
                self.assertTemplateUsed(odgovor, "greske/404.html")
                self.assertNotContains(odgovor, "URLconf", status_code=404)
                self.assertNotContains(odgovor, "DEBUG = True", status_code=404)


class ZapisiBezTokenaTest(SimpleTestCase):
    def test_skrati_putanju(self):
        self.assertEqual(skrati_putanju(f"/g/K7M4QX/o/{TOKEN}/"), "/g/K7M4QX/o/***/")
        self.assertEqual(skrati_putanju("/vlasnik/prijava/?sesame=tajna"), "/vlasnik/prijava/")
        self.assertEqual(skrati_putanju("/g/K7M4QX/123456789/slika/42/"), "/g/K7M4QX/123456789/slika/42/")
        self.assertEqual(skrati_putanju(None), "")

    def test_django_zapis_greske_bez_tokena(self):
        zapis = logging.LogRecord(
            "django.request", logging.ERROR, __file__, 1,
            "%s: %s", ("Internal Server Error", f"/g/K7M4QX/o/{TOKEN}/"), None,
        )
        self.assertTrue(BezTokena().filter(zapis))
        self.assertEqual(zapis.getMessage(), "Internal Server Error: /g/K7M4QX/o/***/")

    def test_gunicorn_zapis_bez_tokena_ip_adrese_i_upita(self):
        from gunicorn.config import Config

        spec = importlib.util.spec_from_file_location("gunicorn_postavke", settings.BASE_DIR / "gunicorn.conf.py")
        postavke = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(postavke)
        dnevnik = postavke.ZapisBezTokena(Config())

        class Odgovor:
            status = "200 OK"
            sent = 512
            headers = [("Set-Cookie", "sessionid=tajna-sesija")]

        environ = {
            "REQUEST_METHOD": "GET",
            "RAW_URI": f"/g/K7M4QX/o/{TOKEN}/?x=tajni-upit",
            "PATH_INFO": f"/g/K7M4QX/o/{TOKEN}/",
            "QUERY_STRING": "x=tajni-upit",
            "SERVER_PROTOCOL": "HTTP/1.1",
            "REMOTE_ADDR": "203.0.113.7",
            "HTTP_REFERER": f"https://demo.example.com/g/K7M4QX/o/{TOKEN}/",
        }
        zahtjev = [("COOKIE", "sessionid=tajna-sesija"), ("REFERER", environ["HTTP_REFERER"])]
        atomi = dnevnik.atoms_wrapper_class(
            dnevnik.atoms(Odgovor(), zahtjev, environ, datetime.timedelta(milliseconds=12))
        )

        redak = postavke.access_log_format % atomi
        self.assertIn('"GET /g/K7M4QX/o/***/" 200 512 12ms', redak)
        # I kad bi netko proširio format, tajni podaci nisu dostupni.
        siroki_format = '%(h)s %(r)s %(q)s %(f)s %(a)s %({cookie}i)s %({set-cookie}o)s %({raw_uri}e)s'
        redak = siroki_format % atomi
        for tajna in (TOKEN, "203.0.113.7", "tajni-upit", "tajna-sesija"):
            self.assertNotIn(tajna, redak)
