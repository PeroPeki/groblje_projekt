"""P-28: priprema, slanje i potvrda uploada. Bez stvarnog R2 (mock)."""

import json
import threading
import time
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature

from aktivacija.views import SESIJA_GROB
from mediji.models import Medij

from .pomocno import PrivremeniMediji, napravi_grob
from .test_pohrana import LAZNI_R2

MB = 1024**2


class UploadBaza(PrivremeniMediji, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.grob, cls.pokojnik, cls.ana = napravi_grob("MED256", "ana@example.com")
        cls.tudji_grob, cls.tudji_pokojnik, cls.boris = napravi_grob(
            "MED257", "boris@example.com", naziv="Obitelj Tuđić"
        )

    def setUp(self):
        super().setUp()
        self.client.force_login(self.ana)

    def priprema(self, kod="MED256", **polja):
        podaci = {"pokojnik_id": self.pokojnik.pk, "naziv": "IMG_0001.JPG", "vrsta": "image/jpeg", "velicina": 1000}
        podaci.update(polja)
        return self.client.post(
            f"/vlasnik/{kod}/mediji/priprema/", json.dumps(podaci), content_type="application/json"
        )

    def poslano(self, medij):
        return self.client.post(f"/vlasnik/MED256/mediji/{medij.pk}/poslano/")


class PripremaTest(UploadBaza):
    def test_slika_dobiva_link_za_slanje(self):
        odgovor = self.priprema()
        self.assertEqual(odgovor.status_code, 200)
        podaci = odgovor.json()
        medij = Medij.objects.get(pk=podaci["id"])
        self.assertEqual(medij.status, Medij.Status.CEKA_UPLOAD)
        self.assertEqual(medij.vrsta, Medij.Vrsta.SLIKA)
        self.assertEqual(medij.velicina_bajtova, 1000)
        self.assertRegex(medij.kljuc_izvornika, rf"^ulaz/{self.grob.pk}/[0-9a-f]{{32}}$")
        self.assertNotIn("IMG_0001", medij.kljuc_izvornika)
        self.assertEqual(podaci["metoda"], "PUT")
        self.assertEqual(podaci["zaglavlja"], {"Content-Type": "image/jpeg"})
        self.assertTrue(podaci["url"].startswith(f"/mediji/prijem/{medij.pk}/"))
        self.assertEqual(podaci["poslano_url"], f"/vlasnik/MED256/mediji/{medij.pk}/poslano/")

    def test_heic_bez_mime_tipa_prepoznaje_se_po_nastavku(self):
        odgovor = self.priprema(naziv="IMG_0002.HEIC", vrsta="")
        self.assertEqual(odgovor.status_code, 200)
        self.assertEqual(odgovor.json()["zaglavlja"]["Content-Type"], "image/heic")

    def test_video_mov(self):
        odgovor = self.priprema(naziv="IMG_0003.MOV", vrsta="video/quicktime", velicina=500 * MB)
        self.assertEqual(odgovor.status_code, 200)
        self.assertEqual(Medij.objects.get().vrsta, Medij.Vrsta.VIDEO)

    def test_nepodrzana_vrsta(self):
        for vrsta, naziv in [("application/pdf", "a.pdf"), ("text/html", "a.html"), ("", "a.exe")]:
            with self.subTest(vrsta=vrsta):
                odgovor = self.priprema(vrsta=vrsta, naziv=naziv)
                self.assertEqual(odgovor.status_code, 400)
                self.assertIn("nije podržana", odgovor.json()["greska"])
        self.assertFalse(Medij.objects.exists())

    def test_prevelika_slika_odbija_se_prije_slanja(self):
        odgovor = self.priprema(velicina=30 * MB + 1)
        self.assertEqual(odgovor.status_code, 400)
        self.assertIn("Slika je veća od 30 MB", odgovor.json()["greska"])
        self.assertEqual(self.priprema(velicina=30 * MB).status_code, 200)

    def test_prevelik_video_odbija_se_prije_slanja(self):
        odgovor = self.priprema(vrsta="video/mp4", naziv="a.mp4", velicina=1024**3 + 1)
        self.assertEqual(odgovor.status_code, 400)
        self.assertIn("Video je veći od 1 GB", odgovor.json()["greska"])
        self.assertFalse(Medij.objects.exists())

    def test_neispravna_velicina(self):
        for velicina in (0, -5, "100", 1.5, None, True):
            with self.subTest(velicina=velicina):
                self.assertEqual(self.priprema(velicina=velicina).status_code, 400)

    def test_neispravan_json(self):
        odgovor = self.client.post("/vlasnik/MED256/mediji/priprema/", "nije json", content_type="application/json")
        self.assertEqual(odgovor.status_code, 400)

    def test_301_slika_u_grobu_se_odbija(self):
        Medij.objects.bulk_create(
            Medij(pokojnik=self.pokojnik, vrsta="slika", status="gotov", velicina_bajtova=10) for _ in range(299)
        )
        self.assertEqual(self.priprema().status_code, 200)  # 300. slika
        odgovor = self.priprema()  # 301.
        self.assertEqual(odgovor.status_code, 400)
        self.assertIn("300 slika", odgovor.json()["greska"])
        # Slike s greškom ne zauzimaju mjesto.
        Medij.objects.filter(pk=Medij.objects.last().pk).update(status=Medij.Status.GRESKA)
        self.assertEqual(self.priprema().status_code, 200)

    def test_kvota_vrijedi_za_cijeli_grob(self):
        drugi = self.grob.pokojnici.create(ime="Josip", prezime="Medić")
        Medij.objects.create(pokojnik=drugi, vrsta="video", status="gotov", velicina_bajtova=2 * 1024**3 - 500)
        self.assertEqual(self.priprema(velicina=500).status_code, 200)
        odgovor = self.priprema(velicina=1)
        self.assertEqual(odgovor.status_code, 400)
        self.assertIn("nema dovoljno mjesta", odgovor.json()["greska"])

    def test_20_minuta_videa_odbija_novi_video(self):
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="gotov", trajanje_sekundi=1200)
        odgovor = self.priprema(vrsta="video/mp4", naziv="a.mp4")
        self.assertEqual(odgovor.status_code, 400)
        self.assertIn("20 minuta", odgovor.json()["greska"])

    def test_tudji_grob_vraca_404(self):
        self.assertEqual(self.priprema(kod="MED257", pokojnik_id=self.tudji_pokojnik.pk).status_code, 404)

    def test_pokojnik_iz_tudjeg_groba_vraca_404(self):
        self.assertEqual(self.priprema(pokojnik_id=self.tudji_pokojnik.pk).status_code, 404)
        self.assertFalse(Medij.objects.exists())

    def test_neprijavljen_ide_na_prijavu(self):
        self.client.logout()
        odgovor = self.priprema()
        self.assertEqual(odgovor.status_code, 302)
        self.assertFalse(Medij.objects.exists())

    def test_samo_post(self):
        self.assertEqual(self.client.get("/vlasnik/MED256/mediji/priprema/").status_code, 405)

    @override_settings(**LAZNI_R2)
    def test_uz_r2_vraca_potpisani_put_s_velicinom(self):
        with mock.patch("mediji.pohrana.r2_klijent") as klijent:
            klijent.return_value.generate_presigned_url.return_value = "https://r2.example/potpisano"
            odgovor = self.priprema(velicina=1234)
        self.assertEqual(odgovor.json()["url"], "https://r2.example/potpisano")
        argumenti = klijent.return_value.generate_presigned_url.call_args
        self.assertEqual(argumenti.args, ("put_object",))
        self.assertEqual(argumenti.kwargs["ExpiresIn"], 900)
        self.assertEqual(
            argumenti.kwargs["Params"],
            {
                "Bucket": "vjecnaspomen-test",
                "Key": Medij.objects.get().kljuc_izvornika,
                "ContentType": "image/jpeg",
                "ContentLength": 1234,
            },
        )


class PoslanoTest(UploadBaza):
    def napravi(self, velicina=5):
        return Medij.objects.create(
            pokojnik=self.pokojnik, vrsta="slika", kljuc_izvornika=f"ulaz/{self.grob.pk}/abc", velicina_bajtova=velicina
        )

    def test_ispravna_datoteka_ide_u_obradu_nakon_commita(self):
        medij = self.napravi()
        default_storage.save(medij.kljuc_izvornika, ContentFile(b"12345"))
        with mock.patch("mediji.upload.async_task") as zadatak:
            with self.captureOnCommitCallbacks(execute=True):
                odgovor = self.poslano(medij)
                zadatak.assert_not_called()  # još nije commitano
        self.assertEqual(odgovor.status_code, 200)
        zadatak.assert_called_once_with("mediji.zadaci.obradi", medij.pk)
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.U_OBRADI)

    def test_ponovljena_potvrda_ne_pokrece_obradu_dvaput(self):
        medij = self.napravi()
        default_storage.save(medij.kljuc_izvornika, ContentFile(b"12345"))
        with mock.patch("mediji.upload.async_task") as zadatak:
            with self.captureOnCommitCallbacks(execute=True):
                self.poslano(medij)
                self.poslano(medij)
        self.assertEqual(zadatak.call_count, 1)

    def test_datoteka_nije_stigla(self):
        odgovor = self.poslano(self.napravi())
        self.assertEqual(odgovor.status_code, 400)
        self.assertIn("nije stigla", odgovor.json()["greska"])

    def test_pogresna_velicina_ne_prolazi(self):
        medij = self.napravi(velicina=5)
        default_storage.save(medij.kljuc_izvornika, ContentFile(b"1234567890"))
        odgovor = self.poslano(medij)
        self.assertEqual(odgovor.status_code, 400)
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GRESKA)
        self.assertFalse(default_storage.exists(medij.kljuc_izvornika))

    @override_settings(**LAZNI_R2)
    def test_uz_r2_velicina_iz_head_object(self):
        medij = self.napravi(velicina=5)
        with mock.patch("mediji.pohrana.r2_klijent") as klijent, mock.patch("mediji.pohrana.default_storage") as pohrana:
            klijent.return_value.head_object.return_value = {"ContentLength": 6}
            odgovor = self.poslano(medij)
        self.assertEqual(odgovor.status_code, 400)
        klijent.return_value.head_object.assert_called_once_with(Bucket="vjecnaspomen-test", Key=medij.kljuc_izvornika)
        pohrana.delete.assert_called_once_with(medij.kljuc_izvornika)

    def test_tudji_medij_vraca_404(self):
        tudji = Medij.objects.create(pokojnik=self.tudji_pokojnik, vrsta="slika", kljuc_izvornika="ulaz/x/y")
        self.assertEqual(self.poslano(tudji).status_code, 404)
        self.assertEqual(self.client.post(f"/vlasnik/MED257/mediji/{tudji.pk}/poslano/").status_code, 404)


@override_settings(DEBUG=True)
class LokalniPrijemTest(UploadBaza):
    def pripremi(self, velicina=5, vrsta="image/jpeg"):
        podaci = self.priprema(velicina=velicina, vrsta=vrsta).json()
        return Medij.objects.get(pk=podaci["id"]), podaci["url"]

    def test_cijeli_tok_bez_r2(self):
        medij, url = self.pripremi()
        odgovor = self.client.put(url, b"12345", content_type="image/jpeg")
        self.assertEqual(odgovor.status_code, 200)
        self.assertTrue((self.media_root / medij.kljuc_izvornika).exists())
        with mock.patch("mediji.upload.async_task"):
            self.assertEqual(self.poslano(medij).status_code, 200)

    def test_veca_datoteka_od_prijavljene_ne_prolazi(self):
        medij, url = self.pripremi(velicina=5)
        self.assertEqual(self.client.put(url, b"123456", content_type="image/jpeg").status_code, 403)
        self.assertFalse(default_storage.exists(medij.kljuc_izvornika))

    def test_druga_vrsta_od_prijavljene_ne_prolazi(self):
        _, url = self.pripremi()
        self.assertEqual(self.client.put(url, b"12345", content_type="text/html").status_code, 403)

    def test_token_vrijedi_samo_za_svoj_medij(self):
        prvi, url = self.pripremi()
        drugi, _ = self.pripremi()
        tudji_url = url.replace(f"/prijem/{prvi.pk}/", f"/prijem/{drugi.pk}/")
        self.assertEqual(self.client.put(tudji_url, b"12345", content_type="image/jpeg").status_code, 403)

    def test_istekao_token(self):
        with mock.patch("django.core.signing.time.time", return_value=time.time() - 901):
            _, url = self.pripremi()
        self.assertEqual(self.client.put(url, b"12345", content_type="image/jpeg").status_code, 403)

    def test_ne_moze_se_poslati_dvaput_nakon_potvrde(self):
        medij, url = self.pripremi()
        self.client.put(url, b"12345", content_type="image/jpeg")
        with mock.patch("mediji.upload.async_task"):
            self.poslano(medij)
        self.assertEqual(self.client.put(url, b"54321", content_type="image/jpeg").status_code, 403)

    def test_samo_put(self):
        _, url = self.pripremi()
        self.assertEqual(self.client.post(url, b"12345", content_type="image/jpeg").status_code, 405)

    def test_bez_debuga_ne_postoji(self):
        _, url = self.pripremi()
        with override_settings(DEBUG=False):
            self.assertEqual(self.client.put(url, b"12345", content_type="image/jpeg").status_code, 404)

    def test_uz_r2_ne_postoji(self):
        _, url = self.pripremi()
        with override_settings(**LAZNI_R2):
            self.assertEqual(self.client.put(url, b"12345", content_type="image/jpeg").status_code, 404)


class CarobnjakUploadTest(UploadBaza):
    """Korak 4 čarobnjaka: upload bez prijave, uz oznaku u sesiji."""

    def setUp(self):
        super().setUp()
        self.client.logout()

    def oznaci(self, grob, vrijeme=None):
        sesija = self.client.session
        sesija[SESIJA_GROB] = {"grob_id": grob.pk, "vrijeme": vrijeme or time.time()}
        sesija.save()

    def priprema_carobnjak(self, kod="MED256"):
        podaci = {"pokojnik_id": self.pokojnik.pk, "naziv": "a.jpg", "vrsta": "image/jpeg", "velicina": 5}
        return self.client.post(f"/mediji/aktivacija/{kod}/priprema/", json.dumps(podaci), content_type="application/json")

    def test_tko_je_upravo_aktivirao_grob_moze_slati(self):
        self.oznaci(self.grob)
        odgovor = self.priprema_carobnjak()
        self.assertEqual(odgovor.status_code, 200)
        medij_id = odgovor.json()["id"]
        self.assertEqual(odgovor.json()["poslano_url"], f"/mediji/aktivacija/MED256/{medij_id}/poslano/")
        self.assertEqual(self.client.post(odgovor.json()["poslano_url"]).status_code, 400)  # datoteka nije stigla

    def test_bez_oznake_404(self):
        self.assertEqual(self.priprema_carobnjak().status_code, 404)
        self.assertFalse(Medij.objects.exists())

    def test_oznaka_drugog_groba_404(self):
        self.oznaci(self.tudji_grob)
        self.assertEqual(self.priprema_carobnjak().status_code, 404)

    def test_stara_oznaka_404(self):
        self.oznaci(self.grob, vrijeme=time.time() - 61 * 60)
        self.assertEqual(self.priprema_carobnjak().status_code, 404)

    def test_oznaka_ne_otvara_vlasnicki_dio(self):
        self.oznaci(self.grob)
        self.assertEqual(self.priprema().status_code, 302)

    def test_korak_4_ima_gumb_za_upload(self):
        self.oznaci(self.grob)
        odgovor = self.client.get("/aktivacija/MED256/slike/")
        self.assertContains(odgovor, 'data-priprema-url="/mediji/aktivacija/MED256/priprema/"')
        self.assertContains(odgovor, 'accept="image/*,video/*" multiple')


class PopisMedijaTest(UploadBaza):
    def test_popis_s_iskoristenoscu_i_osvjezavanjem(self):
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="u_obradi")
        odgovor = self.client.get(f"/vlasnik/MED256/pokojnik/{self.pokojnik.pk}/mediji/")
        self.assertContains(odgovor, "1 od 300 slika, 0 od 20 minuta videa")
        self.assertContains(odgovor, "every 5s")
        self.assertContains(odgovor, 'data-priprema-url="/vlasnik/MED256/mediji/priprema/"')

    def test_bez_obrade_nema_stalnog_osvjezavanja(self):
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="greska", poruka_greske="Oštećena.")
        odgovor = self.client.get(f"/vlasnik/MED256/pokojnik/{self.pokojnik.pk}/mediji/", headers={"HX-Request": "true"})
        self.assertNotContains(odgovor, "every 5s")
        self.assertContains(odgovor, "Oštećena.")
        self.assertNotContains(odgovor, "<html")

    def test_kratki_video_ne_pise_nula_minuta(self):
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="gotov", trajanje_sekundi=20)
        odgovor = self.client.get(f"/vlasnik/MED256/pokojnik/{self.pokojnik.pk}/mediji/")
        self.assertContains(odgovor, "0 od 300 slika, 1 od 20 minuta videa")

    def test_pokojnik_iz_tudjeg_groba_404(self):
        odgovor = self.client.get(f"/vlasnik/MED256/pokojnik/{self.tudji_pokojnik.pk}/mediji/")
        self.assertEqual(odgovor.status_code, 404)


@skipUnlessDBFeature("has_select_for_update")
class IstovremeniUploadTest(PrivremeniMediji, TransactionTestCase):
    """Istovremeni zahtjevi ne smiju zajedno prijeći kvotu (zaključan red groba)."""

    def test_samo_jedan_dobiva_zadnje_mjesto(self):
        grob, pokojnik, ana = napravi_grob("MED258", "ana@example.com")
        Medij.objects.bulk_create(
            Medij(pokojnik=pokojnik, vrsta="slika", status="gotov") for _ in range(299)
        )
        podaci = json.dumps({"pokojnik_id": pokojnik.pk, "naziv": "a.jpg", "vrsta": "image/jpeg", "velicina": 5})
        statusi, start = [], threading.Barrier(6)

        def posalji():
            try:
                klijent = self.client_class()
                klijent.force_login(ana)
                start.wait()
                odgovor = klijent.post("/vlasnik/MED258/mediji/priprema/", podaci, content_type="application/json")
                statusi.append(odgovor.status_code)
            finally:
                connection.close()

        niti = [threading.Thread(target=posalji) for _ in range(6)]
        for nit in niti:
            nit.start()
        for nit in niti:
            nit.join()
        self.assertEqual(sorted(statusi), [200, 400, 400, 400, 400, 400])
        self.assertEqual(Medij.objects.filter(pokojnik__grob=grob).count(), 300)
