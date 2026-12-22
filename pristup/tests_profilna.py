"""Profilna slika na profilu i na popisu pokojnika groba (P-31, dorada).

Posjetitelj vidi profilnu sliku samo kad je gotova, neskrivena slika tog
pokojnika, i to kroz potpisani link. Inače ostaje neutralni prazni okvir.
"""

import re

from django.test import TestCase, override_settings

from jezgra.models import Pokojnik
from mediji.models import Medij
from mediji.tests.test_pohrana import BezMreze
from mediji.tests.test_prikaz import S3_LAZNI, MedijiBaza


class ProfilnaNaProfiluTest(BezMreze, MedijiBaza):
    def postavi_profilnu(self, medij, pokojnik=None):
        pokojnik = pokojnik or self.pokojnik
        Pokojnik.objects.filter(pk=pokojnik.pk).update(profilna_slika=medij)

    def profil(self):
        self.upisi_lozinku()
        return self.client.get(f"/g/MED289/{self.pokojnik.pk}/")

    def test_gotova_profilna_se_prikazuje_kroz_potpisani_link(self):
        slika = self.medij()
        self.postavi_profilnu(slika)
        odgovor = self.profil()
        self.assertEqual(odgovor.context["profilna_slika"], slika)
        self.assertContains(odgovor, 'id="profilna-slika"')
        html = odgovor.content.decode()
        src = re.search(r'id="profilna-slika"[^>]*src="([^"]+)"', html)
        self.assertIsNotNone(src)
        self.assertIn("/mediji/datoteka/", src[1])

    def test_profilna_na_r2_ima_potpis_i_rok(self):
        slika = self.medij()
        self.postavi_profilnu(slika)
        self.upisi_lozinku()
        with override_settings(STORAGES=S3_LAZNI):
            html = self.client.get(f"/g/MED289/{self.pokojnik.pk}/").content.decode()
        src = re.search(r'id="profilna-slika"[^>]*src="([^"]+)"', html)[1]
        self.assertIn("X-Amz-Signature=", src)
        self.assertIn("X-Amz-Expires=3600", src)

    def test_nevidljiva_profilna_se_ne_prikazuje(self):
        for polja in ({"skriven": True}, {"status": "u_obradi"}, {"status": "greska"}, {"vrsta": "video"}):
            with self.subTest(**polja):
                medij = self.medij(**polja)
                self.postavi_profilnu(medij)
                odgovor = self.profil()
                self.assertIsNone(odgovor.context["profilna_slika"])
                self.assertNotContains(odgovor, 'id="profilna-slika"')
                self.assertContains(odgovor, 'id="profilna-prazno"')

    def test_tudja_slika_kao_profilna_se_ne_prikazuje(self):
        # Npr. podatak promijenjen u adminu: slika drugog groba ne smije procuriti.
        tudja = self.medij(pokojnik=self.tudji_pokojnik)
        self.postavi_profilnu(tudja)
        odgovor = self.profil()
        self.assertIsNone(odgovor.context["profilna_slika"])
        self.assertNotContains(odgovor, "/mediji/datoteka/")

    def test_bez_profilne_prazni_okvir(self):
        odgovor = self.profil()
        self.assertContains(odgovor, 'id="profilna-prazno"')
        self.assertNotContains(odgovor, 'id="profilna-slika"')

    def test_profilna_ne_dodaje_upite(self):
        # Profilna se traži među već dohvaćenim medijima, bez novog upita.
        slika = self.medij()
        self.postavi_profilnu(slika)
        self.upisi_lozinku()
        url = f"/g/MED289/{self.pokojnik.pk}/"
        self.client.get(url)
        Pokojnik.objects.filter(pk=self.pokojnik.pk).update(profilna_slika=None)
        with self.assertNumQueries(6) as bez:
            self.client.get(url)
        self.postavi_profilnu(slika)
        with self.assertNumQueries(len(bez.captured_queries)):
            self.client.get(url)

    def test_zakljucani_ekran_ne_prikazuje_profilnu(self):
        slika = self.medij()
        self.postavi_profilnu(slika)
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/")
        self.assertTemplateUsed(odgovor, "javno/zakljucano.html")
        self.assertNotContains(odgovor, "profilna")
        self.assertNotContains(odgovor, "/mediji/datoteka/")


class ProfilnaNaPopisuTest(BezMreze, MedijiBaza):
    def setUp(self):
        super().setUp()
        self.drugi = Pokojnik.objects.create(grob=self.grob, ime="Pero", prezime="Medić")

    def popis(self):
        self.upisi_lozinku()
        return self.client.get("/g/MED289/")

    def test_popis_prikazuje_vidljive_profilne(self):
        slika = self.medij()
        skrivena = self.medij(pokojnik=self.drugi, skriven=True)
        Pokojnik.objects.filter(pk=self.pokojnik.pk).update(profilna_slika=slika)
        Pokojnik.objects.filter(pk=self.drugi.pk).update(profilna_slika=skrivena)
        odgovor = self.popis()
        self.assertTemplateUsed(odgovor, "javno/grob.html")
        po_pokojniku = {p.pk: p.vidljiva_profilna for p in odgovor.context["pokojnici"]}
        self.assertEqual(po_pokojniku, {self.pokojnik.pk: slika, self.drugi.pk: None})
        self.assertEqual(odgovor.content.decode().count("/mediji/datoteka/"), 1)

    def test_slika_drugog_pokojnika_nije_profilna(self):
        # Profilna mora pripadati baš tom pokojniku, ne samo istom grobu.
        slika = self.medij()
        Pokojnik.objects.filter(pk=self.drugi.pk).update(profilna_slika=slika)
        odgovor = self.popis()
        self.assertEqual([p.vidljiva_profilna for p in odgovor.context["pokojnici"]], [None, None])
        self.assertNotContains(odgovor, "/mediji/datoteka/")

    def test_broj_upita_popisa(self):
        # grob i pokojnici (kolačić pristupa ne treba bazu); profilne su još jedan upit
        # za cijeli popis, i to samo kad netko ima profilnu.
        self.upisi_lozinku()
        with self.assertNumQueries(2):
            self.client.get("/g/MED289/")
        Pokojnik.objects.filter(pk=self.pokojnik.pk).update(profilna_slika=self.medij())
        Pokojnik.objects.filter(pk=self.drugi.pk).update(profilna_slika=self.medij(pokojnik=self.drugi))
        with self.assertNumQueries(3):
            self.client.get("/g/MED289/")

    def test_zakljucani_ekran_popisa_ne_prikazuje_slike(self):
        slika = self.medij()
        Pokojnik.objects.filter(pk=self.pokojnik.pk).update(profilna_slika=slika)
        odgovor = self.client.get("/g/MED289/")
        self.assertTemplateUsed(odgovor, "javno/zakljucano.html")
        self.assertNotContains(odgovor, "/mediji/datoteka/")
        self.assertEqual(Medij.objects.count(), 1)
