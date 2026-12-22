"""P-26: privatna pohrana i potpisani, vremenski ograničeni linkovi."""

import os
import re
import subprocess
import sys
import time
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings

from mediji import pohrana
from mediji.models import Medij

from .pomocno import PrivremeniMediji, napravi_grob

LAZNI_R2 = {
    "R2_BUCKET": "vjecnaspomen-test",
    "R2_ENDPOINT": "https://primjer.r2.cloudflarestorage.com",
    "R2_ACCESS_KEY_ID": "lazni-kljuc",
    "R2_SECRET_ACCESS_KEY": "lazna-tajna",
}


class PutanjeTest(TestCase):
    def test_kljuc_nema_ime_pokojnika_ni_naziv_datoteke(self):
        grob, pokojnik, _ = napravi_grob("MED234", "a@example.com")
        medij = Medij(pokojnik=pokojnik, vrsta=Medij.Vrsta.SLIKA)
        putanja = pohrana.putanja_medija(medij, "Ivana Medić na moru.webp")
        self.assertRegex(putanja, rf"^grobovi/{grob.pk}/[0-9a-f]{{32}}\.webp$")
        self.assertRegex(pohrana.kljuc_izvornika(grob.pk), rf"^ulaz/{grob.pk}/[0-9a-f]{{32}}$")

    def test_nepoznat_nastavak_ne_prolazi(self):
        _, pokojnik, _ = napravi_grob("MED235", "a@example.com")
        medij = Medij(pokojnik=pokojnik)
        self.assertTrue(pohrana.putanja_medija(medij, "x.php").endswith(".bin"))


class LokalniPrikazTest(PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.ime = default_storage.save("grobovi/1/abc.webp", ContentFile(b"RIFF0123456789"))

    @override_settings(DEBUG=True)
    def test_potpisani_link_radi(self):
        url = default_storage.url(self.ime)
        self.assertNotIn(self.ime, url)  # ključ se ne vidi u linku, samo potpis
        odgovor = self.client.get(url)
        self.assertEqual(odgovor.status_code, 200)
        self.assertEqual(b"".join(odgovor.streaming_content), b"RIFF0123456789")
        self.assertEqual(odgovor["Content-Type"], "image/webp")

    @override_settings(DEBUG=True)
    def test_promijenjen_potpis_ne_radi(self):
        url = default_storage.url(self.ime)
        self.assertEqual(self.client.get(url[:-3] + "xx/").status_code, 404)
        self.assertEqual(self.client.get("/media/grobovi/1/abc.webp").status_code, 404)

    @override_settings(DEBUG=True)
    def test_link_stariji_od_sat_vremena_ne_radi(self):
        sada = time.time()
        with mock.patch("django.core.signing.time.time", return_value=sada - 3601):
            url = default_storage.url(self.ime)
        self.assertEqual(self.client.get(url).status_code, 404)
        with mock.patch("django.core.signing.time.time", return_value=sada - 3500):
            url = default_storage.url(self.ime)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_bez_debuga_lokalni_prikaz_ne_postoji(self):
        url = default_storage.url(self.ime)
        self.assertEqual(self.client.get(url).status_code, 404)

    @override_settings(DEBUG=True, **LAZNI_R2)
    def test_uz_r2_lokalni_prikaz_ne_postoji(self):
        url = pohrana.LokalnaPohrana().url(self.ime)
        self.assertEqual(self.client.get(url).status_code, 404)

    @override_settings(DEBUG=True)
    def test_samo_datoteke_obradjenih_medija(self):
        ulaz = default_storage.save("ulaz/1/izvornik", ContentFile(b"tajno"))
        self.assertEqual(self.client.get(default_storage.url(ulaz)).status_code, 404)

    @override_settings(DEBUG=True)
    def test_raspon_za_safari(self):
        odgovor = self.client.get(default_storage.url(self.ime), headers={"Range": "bytes=4-7"})
        self.assertEqual(odgovor.status_code, 206)
        self.assertEqual(odgovor.content, b"0123")
        self.assertEqual(odgovor["Content-Range"], "bytes 4-7/14")


class BezMreze:
    """Mixin: svaki pokušaj stvarnog HTTP zahtjeva iz boto3 ruši test."""

    def setUp(self):
        super().setUp()
        zakrpa = mock.patch(
            "botocore.httpsession.URLLib3Session.send",
            side_effect=AssertionError("Test ne smije slati zahtjev prema R2."),
        )
        zakrpa.start()
        self.addCleanup(zakrpa.stop)


class R2BezMrezeTest(BezMreze, TestCase):
    """Potpisivanje se radi lokalno, pa se može provjeriti bez zahtjeva prema R2."""

    def test_postavke_s_r2_daju_potpisan_link_od_sat_vremena(self):
        okolina = {**os.environ, **LAZNI_R2}
        kod = "from django.core.files.storage import default_storage as d; print(d.url('grobovi/1/abc.webp'))"
        izlaz = subprocess.run(
            [sys.executable, "manage.py", "shell", "-c", kod],
            capture_output=True, text=True, check=True, timeout=60, env=okolina,
            cwd=settings.BASE_DIR,
        ).stdout.strip().splitlines()
        url = izlaz[-1]
        parametri = parse_qs(urlsplit(url).query)
        self.assertTrue(url.startswith("https://primjer.r2.cloudflarestorage.com/vjecnaspomen-test/grobovi/1/abc.webp?"))
        self.assertIn("X-Amz-Signature", parametri)
        self.assertEqual(parametri["X-Amz-Expires"], ["3600"])

    @override_settings(**LAZNI_R2)
    def test_put_link_potpisuje_velicinu_i_vrstu(self):
        _, pokojnik, _ = napravi_grob("MED236", "a@example.com")
        medij = Medij.objects.create(
            pokojnik=pokojnik, vrsta="slika", kljuc_izvornika="ulaz/1/abc", velicina_bajtova=1234
        )
        url = pohrana.potpisani_put(medij, "image/jpeg")
        parametri = parse_qs(urlsplit(url).query)
        self.assertIn("/vjecnaspomen-test/ulaz/1/abc?", url)
        self.assertEqual(parametri["X-Amz-Expires"], ["900"])
        potpisano = parametri["X-Amz-SignedHeaders"][0].split(";")
        self.assertIn("content-length", potpisano)
        self.assertIn("content-type", potpisano)
        self.assertFalse(any(re.match("x-amz-checksum", p) for p in parametri))

    @override_settings(**LAZNI_R2)
    def test_velicina_iz_head_object(self):
        from botocore.exceptions import ClientError

        with mock.patch("mediji.pohrana.r2_klijent") as klijent:
            klijent.return_value.head_object.return_value = {"ContentLength": 77}
            self.assertEqual(pohrana.velicina_izvornika("ulaz/1/abc"), 77)
            klijent.return_value.head_object.side_effect = ClientError(
                {"Error": {"Code": "404"}}, "HeadObject"
            )
            self.assertIsNone(pohrana.velicina_izvornika("ulaz/1/abc"))

    def test_testovi_koriste_lokalnu_pohranu(self):
        self.assertEqual(settings.R2_BUCKET, "")  # ni kad je R2 upisan u .env
        self.assertEqual(settings.STORAGES["default"]["BACKEND"], "mediji.pohrana.LokalnaPohrana")
