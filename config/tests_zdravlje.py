"""Provjera zdravlja za hosting i adresa servisa na Renderu (P-42)."""

from unittest import mock

from django.conf import settings
from django.test import TestCase, override_settings

from config.tests_produkcija import pokreni_manage

# Kao na hostingu: HTTPS preusmjeravanje uključeno, dopuštena je samo adresa demoa.
HOSTING = {"SECURE_SSL_REDIRECT": True, "ALLOWED_HOSTS": ["demo.example.com"], "DEBUG": False}


@override_settings(**HOSTING)
class ZdravljeTest(TestCase):
    def test_zdravlje_bez_preusmjeravanja_na_https(self):
        odgovor = self.client.get("/zdravlje/", HTTP_HOST="demo.example.com")
        self.assertEqual(odgovor.status_code, 200)
        self.assertEqual(odgovor.content, b"ok")
        self.assertEqual(odgovor["Cache-Control"], "no-store")
        self.assertEqual(odgovor["X-Robots-Tag"], "noindex, nofollow")

    def test_ostale_adrese_i_dalje_idu_na_https(self):
        odgovor = self.client.get("/", HTTP_HOST="demo.example.com")
        self.assertEqual(odgovor.status_code, 301)
        self.assertEqual(odgovor["Location"], "https://demo.example.com/")

    def test_zdravlje_ne_ovisi_o_zaglavlju_host(self):
        odgovor = self.client.get("/zdravlje/", HTTP_HOST="10.0.0.5:8000")
        self.assertEqual(odgovor.status_code, 200)

    def test_head(self):
        self.assertEqual(self.client.head("/zdravlje/", HTTP_HOST="demo.example.com").status_code, 200)

    def test_post_nije_dopusten(self):
        odgovor = self.client.post("/zdravlje/", HTTP_HOST="demo.example.com")
        self.assertEqual(odgovor.status_code, 405)

    def test_baza_ne_odgovara(self):
        with mock.patch("config.zdravlje.connection.cursor", side_effect=RuntimeError("baza")):
            with self.assertLogs("config.zdravlje", "ERROR"):
                odgovor = self.client.get("/zdravlje/", HTTP_HOST="demo.example.com")
        self.assertEqual(odgovor.status_code, 503)
        self.assertNotIn(b"baza", odgovor.content)

    def test_samo_tocna_putanja(self):
        odgovor = self.client.get("/zdravlje/x/", HTTP_HOST="demo.example.com")
        self.assertEqual(odgovor.status_code, 301)

    def test_medusloj_je_ispred_security_middlewarea(self):
        mw = settings.MIDDLEWARE
        self.assertLess(
            mw.index("config.zdravlje.ZdravljeMiddleware"),
            mw.index("django.middleware.security.SecurityMiddleware"),
        )


class AdresaRenderaTest(TestCase):
    PROCITAJ = "from django.conf import settings as s; print(s.ALLOWED_HOSTS, s.CSRF_TRUSTED_ORIGINS)"

    def test_render_adresa_dodana_u_hostove_i_csrf(self):
        rezultat = pokreni_manage(
            "shell", "--no-imports", "-c", self.PROCITAJ,
            ALLOWED_HOSTS="", CSRF_TRUSTED_ORIGINS="", RENDER_EXTERNAL_HOSTNAME="vjecnaspomen.onrender.com",
        )
        self.assertEqual(rezultat.returncode, 0, rezultat.stderr)
        self.assertEqual(
            rezultat.stdout.strip(),
            "['vjecnaspomen.onrender.com'] ['https://vjecnaspomen.onrender.com']",
        )

    def test_vlastita_domena_uz_render_adresu(self):
        rezultat = pokreni_manage(
            "shell", "--no-imports", "-c", self.PROCITAJ,
            ALLOWED_HOSTS="demo.example.com", CSRF_TRUSTED_ORIGINS="https://demo.example.com",
            RENDER_EXTERNAL_HOSTNAME="vjecnaspomen.onrender.com",
        )
        self.assertEqual(rezultat.returncode, 0, rezultat.stderr)
        self.assertEqual(
            rezultat.stdout.strip(),
            "['demo.example.com', 'vjecnaspomen.onrender.com'] "
            "['https://demo.example.com', 'https://vjecnaspomen.onrender.com']",
        )

    def test_bez_rendera_nista_se_ne_dodaje(self):
        rezultat = pokreni_manage(
            "shell", "--no-imports", "-c", self.PROCITAJ,
            ALLOWED_HOSTS="localhost", CSRF_TRUSTED_ORIGINS="", RENDER_EXTERNAL_HOSTNAME="",
        )
        self.assertEqual(rezultat.returncode, 0, rezultat.stderr)
        self.assertEqual(rezultat.stdout.strip(), "['localhost'] []")

    def test_qr_adresa_na_renderu(self):
        procitaj = "from django.conf import settings as s; print(s.QR_BAZNI_URL)"
        bez_vrijednosti = pokreni_manage(
            "shell", "--no-imports", "-c", procitaj,
            QR_BAZNI_URL="", RENDER_EXTERNAL_HOSTNAME="vjecnaspomen.onrender.com",
        )
        self.assertEqual(bez_vrijednosti.returncode, 0, bez_vrijednosti.stderr)
        self.assertEqual(bez_vrijednosti.stdout.strip(), "HTTPS://VJECNASPOMEN.ONRENDER.COM/G/")
        upisana = pokreni_manage(
            "shell", "--no-imports", "-c", procitaj,
            QR_BAZNI_URL="https://demo.example.com/g/", RENDER_EXTERNAL_HOSTNAME="vjecnaspomen.onrender.com",
        )
        self.assertEqual(upisana.stdout.strip(), "HTTPS://DEMO.EXAMPLE.COM/G/")
