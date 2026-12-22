"""Testovi dodavanja na početni zaslon (P-39): manifest, ikone, oznake i uputa."""

import json
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import TestCase
from PIL import Image

from korisnici.models import Korisnik

from .tests import napravi_grob


def staticka(putanja: str) -> Path:
    pronadeno = finders.find(putanja)
    if pronadeno is None:
        raise AssertionError(f"Nema statičke datoteke {putanja}")
    return Path(pronadeno)


class ManifestTest(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manifest = json.loads(staticka("manifest.webmanifest").read_text(encoding="utf-8"))

    def test_osnovna_polja_za_instalaciju(self):
        m = self.manifest
        self.assertEqual(m["name"], "Vječna spomen")
        self.assertTrue(m["short_name"])
        self.assertEqual(m["start_url"], "/vlasnik/")
        self.assertEqual(m["scope"], "/")
        self.assertEqual(m["display"], "standalone")
        self.assertRegex(m["background_color"], r"^#[0-9a-f]{6}$")
        self.assertRegex(m["theme_color"], r"^#[0-9a-f]{6}$")
        self.assertNotIn("prefer_related_applications", m)

    def test_ikone_postoje_i_imaju_navedenu_velicinu(self):
        ikone = self.manifest["icons"]
        svrhe = {(i["sizes"], i.get("purpose", "any")) for i in ikone}
        self.assertIn(("192x192", "any"), svrhe)
        self.assertIn(("512x512", "any"), svrhe)
        self.assertIn(("512x512", "maskable"), svrhe)
        for ikona in ikone:
            # Putanja je relativna prema manifestu, koji je u korijenu statičkih datoteka.
            with Image.open(staticka(ikona["src"])) as slika:
                self.assertEqual(f"{slika.width}x{slika.height}", ikona["sizes"])
                self.assertEqual(slika.format, "PNG")

    def test_ikona_za_iphone_je_180_px_bez_prozirnosti(self):
        with Image.open(staticka("img/ikone/ikona-180.png")) as slika:
            self.assertEqual(slika.size, (180, 180))
            self.assertEqual(slika.mode, "RGB")


class OznakeUBaseTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = Korisnik.objects.create(username="ana", email="ana@example.com")
        cls.grob = napravi_grob("K7M4QX", cls.ana)

    def test_vlasnicki_dio_ima_manifest_i_ikonu(self):
        self.client.force_login(self.ana)
        for adresa in ("/vlasnik/", "/vlasnik/prijava/", "/vlasnik/K7M4QX/"):
            with self.subTest(adresa=adresa):
                odgovor = self.client.get(adresa, follow=True)
                self.assertContains(odgovor, '<link rel="manifest" href="/static/manifest.webmanifest">')
                self.assertContains(odgovor, '<meta name="theme-color" content="#ffffff">')
                self.assertContains(odgovor, '<link rel="apple-touch-icon" href="/static/img/ikone/ikona-180.png">')

    def test_prijava_bez_racuna_takoder_ima_manifest(self):
        # Vlasnik koji nije prijavljen dodaje stranicu prijave, pa start_url /vlasnik/ i dalje radi.
        odgovor = self.client.get("/vlasnik/prijava/")
        self.assertContains(odgovor, 'rel="manifest"')

    def test_javni_dio_nema_manifest_vlasnickog_dijela(self):
        # Posjetitelj koji stranicu groba doda na početni zaslon mora se vratiti na grob,
        # a ne na /vlasnik/ iz manifesta.
        for adresa in ("/g/K7M4QX/", "/"):
            with self.subTest(adresa=adresa):
                odgovor = self.client.get(adresa)
                self.assertEqual(odgovor.status_code, 200)
                self.assertNotContains(odgovor, 'rel="manifest"')
                self.assertContains(odgovor, 'rel="apple-touch-icon"')


class UputaPocetniZaslonTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = Korisnik.objects.create(username="ana", email="ana@example.com")
        napravi_grob("K7M4QX", cls.ana)

    def test_uputa_je_na_popisu_grobova_i_radi_bez_javascripta(self):
        self.client.force_login(self.ana)
        odgovor = self.client.get("/vlasnik/")
        self.assertContains(odgovor, 'id="uputa-pocetni-zaslon"')
        self.assertContains(odgovor, "Dodajte na početni zaslon")
        self.assertContains(odgovor, "Dodaj na početni zaslon")  # iPhone
        self.assertContains(odgovor, "Instaliraj aplikaciju")  # Android
        # Gumb „Zatvori” otkriva tek skripta; bez nje uputa je samo vidljiva.
        self.assertContains(odgovor, 'id="uputa-pocetni-zaslon-zatvori"')
        self.assertContains(odgovor, 'type="button" hidden>')
        self.assertContains(odgovor, "/static/js/uputa_pocetni_zaslon.js")

    def test_skripta_pamti_zatvaranje(self):
        skripta = staticka("js/uputa_pocetni_zaslon.js").read_text(encoding="utf-8")
        self.assertIn("localStorage", skripta)
        self.assertIn("display-mode: standalone", skripta)


class ManifestVrstaTest(TestCase):
    def test_whitenoise_salje_manifest_kao_manifest_json(self):
        from whitenoise.middleware import WhiteNoiseMiddleware

        middleware = WhiteNoiseMiddleware(lambda request: None)
        self.assertEqual(middleware.media_types.get_type("manifest.webmanifest"), "application/manifest+json")
