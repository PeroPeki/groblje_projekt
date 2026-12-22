"""Prazna stanja i poruke za korisnika (Kvaliteta): jasno, na hrvatskom, s „Vi”, bez tehničkih izraza."""

from django.test import TestCase

from korisnici.models import Korisnik
from mediji.models import Medij
from mediji.tests.pomocno import napravi_grob


class PraznaStanjaTest(TestCase):
    def setUp(self):
        self.grob, self.pokojnik, self.ana = napravi_grob("PRZ234", "ana@example.com")
        self.client.force_login(self.ana)

    def test_vlasnik_bez_groba_zna_kako_ga_dodati(self):
        novi = Korisnik.objects.create(username="novi@example.com", email="novi@example.com")
        self.client.force_login(novi)
        odgovor = self.client.get("/vlasnik/")
        self.assertContains(odgovor, "Uz ovu adresu još nema nijednog groba.")
        self.assertContains(odgovor, "skenirajte QR kod na pločici")

    def test_grob_bez_pokojnika_slika_i_poruka(self):
        odgovor = self.client.get(f"/vlasnik/PRZ234/pokojnik/{self.pokojnik.pk}/mediji/")
        self.assertContains(odgovor, "Još nema slika ni videa.")
        self.assertContains(self.client.get("/vlasnik/PRZ234/knjiga/"), "Nema novih poruka.")
        self.assertContains(self.client.get("/vlasnik/PRZ234/zahtjevi/"), "Nema novih zahtjeva.")
        self.pokojnik.delete()
        self.assertContains(self.client.get("/vlasnik/PRZ234/"), "U ovom grobu još nema upisanih pokojnika.")
        self.client.post("/g/PRZ234/", {"lozinka": "lozinka-groba"})
        self.assertContains(self.client.get("/g/PRZ234/"), "Obitelj još nije dodala nijedan profil.")

    def test_partner_bez_aktivacija(self):
        partner = self.grob.partner
        self.grob.delete()
        korisnik = Korisnik.objects.create(username="uprava@example.com", email="uprava@example.com", partner=partner)
        self.client.force_login(korisnik)
        self.assertContains(self.client.get("/partner/"), "Još nijedna pločica nije aktivirana.")
        self.assertContains(self.client.get("/partner/izvjestaj/2021/1/"), "U ovom mjesecu nema aktivacija.")

    def test_medij_koji_se_salje_bez_tehnickog_izraza(self):
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="ceka_upload")
        odgovor = self.client.get(f"/vlasnik/PRZ234/pokojnik/{self.pokojnik.pk}/mediji/")
        self.assertContains(odgovor, "šalje se")
        self.assertNotContains(odgovor, "čeka upload")

    def test_poruka_nakon_brisanja_kaze_sto_je_obrisano(self):
        for vrsta, poruka in (("slika", "Slika je obrisana."), ("video", "Video je obrisan.")):
            with self.subTest(vrsta=vrsta):
                medij = Medij.objects.create(pokojnik=self.pokojnik, vrsta=vrsta, status="greska")
                odgovor = self.client.post(f"/vlasnik/PRZ234/mediji/{medij.pk}/obrisi/", follow=True)
                self.assertContains(odgovor, poruka)

    def test_upload_s_neispravnim_zahtjevom_ne_pise_tehnicku_poruku(self):
        odgovor = self.client.post(
            "/vlasnik/PRZ234/mediji/priprema/", data="nije json", content_type="application/json"
        )
        self.assertEqual(odgovor.status_code, 400)
        self.assertEqual(odgovor.json()["greska"], "Slanje nije uspjelo. Osvježite stranicu i pokušajte ponovno.")
