"""Sigurnosni pregled, S-10: zaglavlje Content-Security-Policy i predlošci bez umetnutog koda."""

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import path

from config import urls as projektni_urlovi
from config.csp import politika

KORIJEN = Path(settings.BASE_DIR)


def direktive(zaglavlje: str) -> dict[str, list[str]]:
    rezultat = {}
    for dio in zaglavlje.split(";"):
        rijeci = dio.split()
        if rijeci:
            rezultat[rijeci[0]] = rijeci[1:]
    return rezultat


class ZaglavljeTest(TestCase):
    def test_stroga_politika_na_javnim_stranicama_i_u_adminu(self):
        for adresa in ("/", "/g/ZZZZZ9/", "/vlasnik/prijava/", "/admin/login/"):
            with self.subTest(adresa=adresa):
                odgovor = self.client.get(adresa)
                self.assertIn("Content-Security-Policy", odgovor.headers)
                d = direktive(odgovor.headers["Content-Security-Policy"])
                self.assertEqual(d["default-src"], ["'self'"])
                self.assertEqual(d["script-src"], ["'self'"])
                self.assertNotIn("'unsafe-inline'", d["script-src"])
                self.assertNotIn("'unsafe-eval'", " ".join(sum(d.values(), [])))
                self.assertEqual(d["style-src"], ["'self'"])
                self.assertEqual(d["object-src"], ["'none'"])
                self.assertEqual(d["base-uri"], ["'none'"])
                self.assertEqual(d["frame-ancestors"], ["'none'"])
                self.assertEqual(d["form-action"], ["'self'"])

    def test_politika_vrijedi_i_za_404(self):
        odgovor = self.client.get("/ne-postoji/")
        self.assertEqual(odgovor.status_code, 404)
        self.assertIn("frame-ancestors 'none'", odgovor.headers["Content-Security-Policy"])


def _pukni(request):
    raise RuntimeError("probna greška")


# Ovaj modul služi i kao ROOT_URLCONF za test stranice 500, s istim handler500 kao projekt.
urlpatterns = [path("pukni/", _pukni)]
handler500 = projektni_urlovi.handler500


@override_settings(ROOT_URLCONF="config.tests_csp", DEBUG=False)
class StranicaGreske500Test(TestCase):
    def test_500_dopusta_samo_svoje_stilove(self):
        self.client.raise_request_exception = False
        with self.assertLogs("django.request", level="ERROR"):
            odgovor = self.client.get("/pukni/")
        self.assertEqual(odgovor.status_code, 500)
        self.assertContains(odgovor, "Došlo je do greške", status_code=500)
        d = direktive(odgovor.headers["Content-Security-Policy"])
        self.assertEqual(d["script-src"], ["'self'"])
        self.assertIn("'unsafe-inline'", d["style-src"])  # samo stilovi te stranice, bez skripti
        self.assertEqual(d["frame-ancestors"], ["'none'"])


class PolitikaR2Test(SimpleTestCase):
    def test_bez_r2_samo_vlastita_adresa(self):
        p = politika("")
        for direktiva in ("img-src", "media-src", "connect-src"):
            self.assertEqual(p[direktiva], ["'self'"])

    def test_s_r2_dopusta_endpoint_i_poddomene_spremnika(self):
        p = politika("https://abc123.r2.cloudflarestorage.com/")
        for direktiva in ("img-src", "media-src", "connect-src"):
            with self.subTest(direktiva=direktiva):
                self.assertEqual(
                    p[direktiva],
                    ["'self'", "https://abc123.r2.cloudflarestorage.com", "https://*.abc123.r2.cloudflarestorage.com"],
                )
        self.assertEqual(p["script-src"], ["'self'"])  # R2 nikad ne smije dati skripte


class PredlosciBezUmetnutogKodaTest(SimpleTestCase):
    """CSP blokira umetnute skripte i stilove, pa ih u predlošcima ne smije biti."""

    # Izvoz se otvara iz ZIP-a bez poslužitelja (CSP se ne primjenjuje), e-mailovi su tekst,
    # a 500 ima vlastitu politiku sa stilovima (config/urls.py).
    IZUZETI = {"izvoz/index.html", "greske/500.html"}

    def predlosci(self):
        mapa = KORIJEN / "templates"
        for datoteka in sorted(mapa.rglob("*.html")):
            ime = datoteka.relative_to(mapa).as_posix()
            if ime not in self.IZUZETI and not ime.startswith("emailovi/"):
                tekst = datoteka.read_text(encoding="utf-8")
                yield ime, re.sub(r"\{#.*?#\}", "", tekst)  # komentari predložaka se ne šalju

    def test_nema_umetnutih_skripti_atributa_dogadaja_ni_stilova(self):
        for ime, tekst in self.predlosci():
            with self.subTest(predlozak=ime):
                for oznaka in re.findall(r"<script\b[^>]*>", tekst):
                    self.assertIn("src=", oznaka, "umetnuta skripta")
                self.assertIsNone(re.search(r"\son[a-z]+\s*=", tekst), "atribut događaja (onclick=…)")
                self.assertIsNone(re.search(r"\shx-on", tekst), "hx-on traži eval")
                self.assertIsNone(re.search(r"\sstyle\s*=", tekst), "atribut style")
                self.assertNotIn("<style", tekst)
                self.assertNotIn("javascript:", tekst)

    def test_htmx_ne_koristi_eval_ni_umetnute_stilove(self):
        osnova = (KORIJEN / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertRegex(osnova, r'<meta name="htmx-config" content=\'[^\']*"allowEval": false')
        self.assertRegex(osnova, r'<meta name="htmx-config" content=\'[^\']*"includeIndicatorStyles": false')

    def test_skripte_ne_koriste_eval_ni_umetnute_stilove(self):
        for datoteka in sorted((KORIJEN / "static" / "js").glob("*.js")):
            tekst = datoteka.read_text(encoding="utf-8")
            with self.subTest(skripta=datoteka.name):
                self.assertIsNone(re.search(r"\beval\(|new Function\(|setAttribute\(\s*[\"'](on|style)", tekst))
                self.assertNotIn("innerHTML", tekst)
