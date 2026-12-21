"""Pregled za partnera (P-38) i stranice grešaka 404 i 500."""

import csv
import io
import re
from unittest import mock

from django.core import mail
from django.test import RequestFactory, TestCase
from django.urls import get_resolver

from jezgra.models import Grob, Pokojnik
from korisnici.models import Korisnik
from partneri.izvjestaji import mjesecni_izvjestaj

from .tests_izvjestaj import Tvornica, zagreb

SADA = zagreb(2027, 2, 10, 12, 0)


def link_iz_poruke(poruka):
    return re.search(r"http://testserver(/vlasnik/potvrda/\S+)", poruka.body).group(1)


@mock.patch("partneri.izvjestaji.timezone.now", return_value=SADA)
class PregledPartneraTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Tvornica.partner("Groblje A")
        cls.b = Tvornica.partner("Groblje B", postotak="30.00")
        serija_a = Tvornica.serija(cls.a)
        cls.plocica_a = Tvornica.plocica(
            serija_a, kod="K7M4QX", aktivirana_u=zagreb(2027, 1, 3, 10, 0), naziv="Obitelj Anić"
        )
        Tvornica.plocica(serija_a, aktivirana_u=zagreb(2027, 2, 1, 0, 30))
        Tvornica.plocica(serija_a)
        Tvornica.plocica(serija_a)
        Tvornica.plocica(
            Tvornica.serija(cls.b), kod="AB2CD3", aktivirana_u=zagreb(2027, 1, 5, 10, 0), naziv="Obitelj Tajnić"
        )
        Pokojnik.objects.create(grob=cls.plocica_a.grob, ime="Marija", prezime="Skrivenić")
        cls.korisnik_a = Korisnik.objects.create(username="a", email="uprava.a@example.com", partner=cls.a)
        cls.korisnik_b = Korisnik.objects.create(username="b", email="uprava.b@example.com", partner=cls.b)
        cls.vlasnik = Korisnik.objects.get(username="kontakt")  # kontakt za prijavu svih grobova

    def test_brojevi_u_pregledu(self, _):
        self.client.force_login(self.korisnik_a)
        odgovor = self.client.get("/partner/")
        self.assertEqual(odgovor.status_code, 200)
        k = odgovor.context
        self.assertEqual((k["na_zalihi"], k["aktivirane"], k["ukupno"]), (2, 2, 4))
        self.assertEqual([m["broj"] for m in k["mjeseci"][:2]], [1, 1])
        self.assertContains(odgovor, 'href="/partner/izvjestaj/2027/1/"')
        self.assertNotContains(odgovor, "Groblje B")

    def test_brojevi_se_slazu_s_izvjestajem(self, _):
        self.client.force_login(self.korisnik_a)
        mjeseci = self.client.get("/partner/").context["mjeseci"]
        for m in mjeseci:
            with self.subTest(mjesec=(m["godina"], m["mjesec"])):
                self.assertEqual(m["broj"], mjesecni_izvjestaj(self.a, m["godina"], m["mjesec"]).broj)
        izvjestaj = self.client.get("/partner/izvjestaj/2027/1/").context["izvjestaj"]
        admin_izvjestaj = mjesecni_izvjestaj(self.a, 2027, 1)
        self.assertEqual(
            (izvjestaj.broj, izvjestaj.ukupno, izvjestaj.udio_partnera),
            (admin_izvjestaj.broj, admin_izvjestaj.ukupno, admin_izvjestaj.udio_partnera),
        )

    def test_partner_a_ne_vidi_partnera_b(self, _):
        self.client.force_login(self.korisnik_a)
        for adresa in (
            "/partner/",
            "/partner/?partner=%d" % self.b.pk,
            "/partner/izvjestaj/2027/1/",
            "/partner/izvjestaj/2027/1/?partner=%d" % self.b.pk,
            "/partner/izvjestaj/2027/1/csv/?partner=%d" % self.b.pk,
        ):
            with self.subTest(adresa=adresa):
                odgovor = self.client.get(adresa)
                self.assertEqual(odgovor.status_code, 200)
                sadrzaj = odgovor.content.decode("utf-8-sig")
                self.assertNotIn("AB2CD3", sadrzaj)
                self.assertNotIn("Tajnić", sadrzaj)
        self.assertEqual(self.client.get("/partner/izvjestaj/2027/1/").context["izvjestaj"].partner, self.a)

    def test_partner_ne_vidi_pokojnike_ni_kontakte(self, _):
        self.client.force_login(self.korisnik_a)
        for adresa in ("/partner/", "/partner/izvjestaj/2027/1/", "/partner/izvjestaj/2027/1/csv/"):
            with self.subTest(adresa=adresa):
                sadrzaj = self.client.get(adresa).content.decode("utf-8-sig")
                self.assertNotIn("Skrivenić", sadrzaj)
                self.assertNotIn("kontakt@example.com", sadrzaj)
                self.assertNotIn("Stjepan", sadrzaj)  # vlasnik iz evidencije uprave
        sadrzaj = self.client.get("/partner/izvjestaj/2027/1/").content.decode()
        self.assertIn("K7M4QX", sadrzaj)
        self.assertIn("Obitelj Anić", sadrzaj)
        self.assertIn(self.plocica_a.grob.oznaka_grobnog_mjesta, sadrzaj)
        # Partner ne može ni u vlasnički dio tog groba.
        self.assertEqual(self.client.get("/vlasnik/K7M4QX/").status_code, 404)

    def test_csv_za_partnera(self, _):
        self.client.force_login(self.korisnik_a)
        odgovor = self.client.get("/partner/izvjestaj/2027/1/csv/")
        self.assertTrue(odgovor.content.startswith(b"\xef\xbb\xbf"))
        redovi = list(csv.reader(io.StringIO(odgovor.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(redovi[1][0], "K7M4QX")

    def test_vlasnik_koji_nije_partner_dobiva_404(self, _):
        self.client.force_login(self.vlasnik)
        for adresa in ("/partner/", "/partner/izvjestaj/2027/1/", "/partner/izvjestaj/2027/1/csv/"):
            with self.subTest(adresa=adresa):
                odgovor = self.client.get(adresa)
                self.assertEqual(odgovor.status_code, 404)
                self.assertTemplateUsed(odgovor, "greske/404.html")

    def test_neprijavljeni_ide_na_prijavu(self, _):
        odgovor = self.client.get("/partner/")
        self.assertEqual(odgovor.status_code, 302)
        self.assertTrue(odgovor["Location"].startswith("/vlasnik/prijava/"))

    def test_neispravan_mjesec_je_404(self, _):
        self.client.force_login(self.korisnik_a)
        for adresa in ("/partner/izvjestaj/2027/13/", "/partner/izvjestaj/2027/0/", "/partner/izvjestaj/1999/5/"):
            with self.subTest(adresa=adresa):
                self.assertEqual(self.client.get(adresa).status_code, 404)

    def test_prijava_linkom_vodi_partnera_na_pregled(self, _):
        self.client.post("/vlasnik/prijava/", {"email": "uprava.a@example.com"})
        link = link_iz_poruke(mail.outbox[-1])
        token = link.split("sesame=")[1]
        odgovor = self.client.post("/vlasnik/potvrda/", {"sesame": token})
        self.assertRedirects(odgovor, "/partner/")
        self.assertRedirects(self.client.get("/vlasnik/prijava/"), "/partner/")

    def test_partner_koji_je_i_kontakt_groba_dolazi_do_oba_dijela(self, _):
        Grob.objects.filter(pk=self.plocica_a.grob.pk).update(kontakt_za_prijavu=self.korisnik_a)
        self.client.force_login(self.korisnik_a)
        pregled = self.client.get("/partner/")
        self.assertContains(pregled, 'href="/vlasnik/"')
        popis = self.client.get("/vlasnik/")
        self.assertContains(popis, "Obitelj Anić")
        self.assertEqual(self.client.get("/vlasnik/K7M4QX/").status_code, 200)

    def test_obicni_vlasnik_i_dalje_ide_na_vlasnik(self, _):
        self.client.post("/vlasnik/prijava/", {"email": "kontakt@example.com"})
        token = link_iz_poruke(mail.outbox[-1]).split("sesame=")[1]
        self.assertRedirects(self.client.post("/vlasnik/potvrda/", {"sesame": token}), "/vlasnik/")
        self.assertNotContains(self.client.get("/vlasnik/"), 'href="/partner/"')


class StraniceGresakaTest(TestCase):
    def test_404_koristi_nas_predlozak(self):
        odgovor = self.client.get("/ovo-ne-postoji/")
        self.assertEqual(odgovor.status_code, 404)
        self.assertTemplateUsed(odgovor, "greske/404.html")
        self.assertContains(odgovor, "Stranica nije pronađena", status_code=404)
        self.assertContains(odgovor, 'name="robots" content="noindex, nofollow"', status_code=404)

    def test_500_radi_bez_baze(self):
        zahtjev = RequestFactory().get("/")
        handler = get_resolver().resolve_error_handler(500)
        with self.assertNumQueries(0):
            odgovor = handler(zahtjev)
        self.assertEqual(odgovor.status_code, 500)
        self.assertIn("Došlo je do greške", odgovor.content.decode())

    def test_500_bez_ikakve_veze_s_bazom(self):
        from django.db.backends.utils import CursorWrapper

        with mock.patch.object(CursorWrapper, "execute", side_effect=RuntimeError("baza ne radi")):
            odgovor = get_resolver().resolve_error_handler(500)(RequestFactory().get("/"))
        self.assertEqual(odgovor.status_code, 500)
