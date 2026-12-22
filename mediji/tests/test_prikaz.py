"""P-31: galerija i video na profilu, veliki prikaz, uređivanje i brisanje medija."""

import re

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings

from jezgra.models import Pokojnik
from mediji.models import Medij

from .pomocno import PrivremeniMediji, napravi_grob
from .test_pohrana import LAZNI_R2, BezMreze

S3_LAZNI = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": LAZNI_R2["R2_BUCKET"],
            "endpoint_url": LAZNI_R2["R2_ENDPOINT"],
            "access_key": "lazni-kljuc",
            "secret_key": "lazna-tajna",
            "region_name": "auto",
            "signature_version": "s3v4",
            "querystring_auth": True,
            "querystring_expire": 3600,
        },
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


class MedijiBaza(PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.grob, self.pokojnik, self.ana = napravi_grob("MED289", "ana@example.com")
        self.tudji_grob, self.tudji_pokojnik, _ = napravi_grob("MED28A", "boris@example.com", naziv="Tuđi")

    def medij(self, pokojnik=None, vrsta="slika", status="gotov", **polja):
        pokojnik = pokojnik or self.pokojnik
        broj = Medij.objects.count()
        nastavak = "mp4" if vrsta == "video" else "webp"
        datoteka = default_storage.save(f"grobovi/{pokojnik.grob_id}/d{broj}.{nastavak}", ContentFile(b"x"))
        slicica = default_storage.save(f"grobovi/{pokojnik.grob_id}/s{broj}.webp", ContentFile(b"y"))
        return Medij.objects.create(
            pokojnik=pokojnik, vrsta=vrsta, status=status, datoteka=datoteka, slicica=slicica,
            redoslijed=broj + 1, **polja,
        )

    def upisi_lozinku(self):
        self.client.post("/g/MED289/", {"lozinka": "lozinka-groba"})


class ProfilTest(BezMreze, MedijiBaza):
    def test_posjetitelj_vidi_samo_gotove_i_neskrivene(self):
        slika = self.medij(opis="Na moru")
        video = self.medij(vrsta="video")
        skrivena = self.medij(skriven=True)
        u_obradi = self.medij(status="u_obradi")
        greska = self.medij(status="greska")
        self.upisi_lozinku()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/")
        self.assertEqual(odgovor.context["slike"], [slika])
        self.assertEqual(odgovor.context["videi"], [video])
        html = odgovor.content.decode()
        self.assertIn(f"/g/MED289/{self.pokojnik.pk}/slika/{slika.pk}/", html)
        self.assertIn('alt="Na moru"', html)
        self.assertIn("playsinline", html)
        self.assertIn('preload="none"', html)
        for nevidljiv in (skrivena, u_obradi, greska):
            self.assertNotIn(f"/slika/{nevidljiv.pk}/", html)
        self.assertEqual(html.count("/mediji/datoteka/"), 3)  # sličica slike, poster i video

    def test_bez_medija(self):
        self.upisi_lozinku()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/")
        self.assertContains(odgovor, "Slike još nisu dodane.")
        self.assertContains(odgovor, "Video još nije dodan.")

    def test_zakljucani_ekran_ne_otkriva_medije(self):
        self.medij()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/")
        self.assertNotContains(odgovor, "/mediji/datoteka/")
        self.assertNotIn("slike", odgovor.context)

    def test_html_nema_nepotpisan_link(self):
        self.medij()
        self.medij(vrsta="video")
        self.upisi_lozinku()
        with override_settings(STORAGES=S3_LAZNI):
            html = self.client.get(f"/g/MED289/{self.pokojnik.pk}/").content.decode()
        linkovi = re.findall(r'(?:src|poster)="([^"]+)"', html)
        linkovi = [link for link in linkovi if "/static/" not in link]
        self.assertEqual(len(linkovi), 3)
        for link in linkovi:
            self.assertIn("X-Amz-Signature=", link)
            self.assertIn("X-Amz-Expires=3600", link)
        self.assertNotIn("/media/", html)


class VelikiPrikazTest(MedijiBaza):
    def test_prethodna_i_sljedeca(self):
        prva, druga, treca = self.medij(), self.medij(), self.medij()
        self.medij(vrsta="video")
        self.upisi_lozinku()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/slika/{druga.pk}/")
        self.assertEqual(odgovor.status_code, 200)
        self.assertEqual(odgovor.context["prethodna"], prva)
        self.assertEqual(odgovor.context["sljedeca"], treca)
        self.assertContains(odgovor, "2 od 3")
        self.assertIsNone(self.client.get(f"/g/MED289/{self.pokojnik.pk}/slika/{prva.pk}/").context["prethodna"])

    def test_slika_tudjeg_groba_ne_otvara_se_promjenom_id(self):
        tudja = self.medij(pokojnik=self.tudji_pokojnik)
        self.upisi_lozinku()
        self.assertEqual(self.client.get(f"/g/MED289/{self.pokojnik.pk}/slika/{tudja.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/g/MED289/{self.tudji_pokojnik.pk}/slika/{tudja.pk}/").status_code, 404)

    def test_skrivena_i_video_nisu_dostupni(self):
        skrivena = self.medij(skriven=True)
        video = self.medij(vrsta="video")
        self.upisi_lozinku()
        for medij in (skrivena, video):
            self.assertEqual(self.client.get(f"/g/MED289/{self.pokojnik.pk}/slika/{medij.pk}/").status_code, 404)

    def test_bez_lozinke_zakljucani_ekran(self):
        slika = self.medij()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/slika/{slika.pk}/")
        self.assertTemplateUsed(odgovor, "javno/zakljucano.html")
        self.assertNotContains(odgovor, "/mediji/datoteka/")


class UredjivanjeTest(MedijiBaza):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.ana)

    def test_opis_htmx_i_obicna_forma(self):
        medij = self.medij()
        odgovor = self.client.post(
            f"/vlasnik/MED289/mediji/{medij.pk}/opis/", {"opis": "  <b>Baka</b> na moru "}, headers={"HX-Request": "true"}
        )
        self.assertEqual(odgovor.status_code, 200)
        self.assertContains(odgovor, "Opis je spremljen.")
        self.assertContains(odgovor, "&lt;b&gt;Baka&lt;/b&gt;")
        medij.refresh_from_db()
        self.assertEqual(medij.opis, "<b>Baka</b> na moru")
        odgovor = self.client.post(f"/vlasnik/MED289/mediji/{medij.pk}/opis/", {"opis": "x" * 501})
        self.assertRedirects(odgovor, f"/vlasnik/MED289/pokojnik/{self.pokojnik.pk}/mediji/")
        medij.refresh_from_db()
        self.assertEqual(medij.opis, "<b>Baka</b> na moru")

    def test_gore_i_dolje(self):
        prva, druga = self.medij(), self.medij()
        self.client.post(f"/vlasnik/MED289/mediji/{druga.pk}/pomakni/", {"smjer": "gore"})
        self.assertEqual(list(self.pokojnik.mediji.values_list("pk", flat=True)), [druga.pk, prva.pk])
        odgovor = self.client.post(
            f"/vlasnik/MED289/mediji/{druga.pk}/pomakni/", {"smjer": "dolje"}, headers={"HX-Request": "true"}
        )
        self.assertTemplateUsed(odgovor, "vlasnik/_mediji.html")
        self.assertEqual(list(self.pokojnik.mediji.values_list("pk", flat=True)), [prva.pk, druga.pk])

    def test_profilna(self):
        slika = self.medij()
        self.client.post(f"/vlasnik/MED289/mediji/{slika.pk}/profilna/")
        self.pokojnik.refresh_from_db()
        self.assertEqual(self.pokojnik.profilna_slika, slika)

    def test_profilna_ne_moze_biti_skrivena_video_ni_tudja(self):
        for medij in (self.medij(skriven=True), self.medij(vrsta="video"), self.medij(status="u_obradi")):
            with self.subTest(medij=medij):
                self.assertEqual(self.client.post(f"/vlasnik/MED289/mediji/{medij.pk}/profilna/").status_code, 404)
        tudja = self.medij(pokojnik=self.tudji_pokojnik)
        self.assertEqual(self.client.post(f"/vlasnik/MED289/mediji/{tudja.pk}/profilna/").status_code, 404)
        self.pokojnik.refresh_from_db()
        self.assertIsNone(self.pokojnik.profilna_slika)

    def test_skriveni_vlasnik_vidi_ali_ga_ne_moze_vratiti(self):
        self.medij(skriven=True)
        odgovor = self.client.get(f"/vlasnik/MED289/pokojnik/{self.pokojnik.pk}/mediji/")
        self.assertContains(odgovor, "sakrio je administrator")
        self.assertNotContains(odgovor, "skriven")  # nema kontrole za skrivanje ni vraćanje

    def test_brisanje_uz_potvrdu_brise_datoteke(self):
        medij = self.medij()
        self.assertContains(self.client.get(f"/vlasnik/MED289/mediji/{medij.pk}/obrisi/"), "Obrisati ovu sliku?")
        self.assertTrue(Medij.objects.filter(pk=medij.pk).exists())
        with self.captureOnCommitCallbacks(execute=True):
            odgovor = self.client.post(f"/vlasnik/MED289/mediji/{medij.pk}/obrisi/")
        self.assertRedirects(odgovor, f"/vlasnik/MED289/pokojnik/{self.pokojnik.pk}/mediji/")
        self.assertFalse(Medij.objects.filter(pk=medij.pk).exists())
        self.assertFalse(default_storage.exists(medij.datoteka.name))
        self.assertFalse(default_storage.exists(medij.slicica.name))

    def test_tudji_medij_se_ne_brise(self):
        tudji = self.medij(pokojnik=self.tudji_pokojnik)
        self.assertEqual(self.client.post(f"/vlasnik/MED289/mediji/{tudji.pk}/obrisi/").status_code, 404)
        self.assertEqual(self.client.post(f"/vlasnik/MED28A/mediji/{tudji.pk}/obrisi/").status_code, 404)
        self.assertTrue(Medij.objects.filter(pk=tudji.pk).exists())

    def test_brisanje_pokojnika_brise_datoteke_medija(self):
        medij = self.medij()
        izvornik = default_storage.save(f"ulaz/{self.grob.pk}/x", ContentFile(b"z"))
        Medij.objects.filter(pk=medij.pk).update(kljuc_izvornika=izvornik)
        with self.captureOnCommitCallbacks(execute=True):
            Pokojnik.objects.get(pk=self.pokojnik.pk).delete()
        for ime in (medij.datoteka.name, medij.slicica.name, izvornik):
            self.assertFalse(default_storage.exists(ime))

    def test_greska_pri_brisanju_datoteke_ne_rusi_zahtjev(self):
        medij = self.medij()
        from unittest import mock

        with mock.patch("mediji.pohrana.default_storage.delete", side_effect=OSError("R2 ne odgovara")):
            with self.assertLogs("mediji.signali", "ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    odgovor = self.client.post(f"/vlasnik/MED289/mediji/{medij.pk}/obrisi/")
        self.assertEqual(odgovor.status_code, 302)
