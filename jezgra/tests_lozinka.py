"""Sigurnosni pregled, S-8: lozinka groba ne smije biti česta ni očita."""

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase

from aktivacija.tests import AKT_KOD, PODACI_GROBA, napravi_plocicu, napravi_seriju
from jezgra.lozinke import provjeri_snagu_lozinke_groba
from jezgra.models import Grob
from korisnici.models import Korisnik


class ProvjeraSnageTest(SimpleTestCase):
    def odbijena(self, lozinka, **kontekst):
        with self.assertRaises(ValidationError, msg=lozinka):
            provjeri_snagu_lozinke_groba(lozinka, **kontekst)

    def test_ceste_i_ocite_lozinke_se_odbijaju(self):
        for lozinka in [
            "123456", "654321", "1234567890", "111111", "000000", "aaaaaa", "ababab", "121212",
            "qwerty", "qwertz", "QWERTZU", "asdfgh", "yxcvbn", "abcdef", "password", "iloveyou",
            "lozinka", "Lozinka123", "šifra1", "obitelj", "Obitelj2024", "2024obitelj", "groblje",
            "volimte", "------", "123123",
        ]:
            with self.subTest(lozinka=lozinka):
                self.odbijena(lozinka)

    def test_naziv_groba_i_kod_ploce_se_odbijaju(self):
        kontekst = {"naziv": "Obitelj Horvat-Kovačić", "kod": "K7M4QX"}
        for lozinka in [
            "Obitelj Horvat-Kovačić", "obiteljhorvatkovacic", "obitelj-horvat-kovacic",
            "horvat", "Horvat123", "KOVACIC", "kovačić1", "K7M4QX", "k7m4qx", "k7m4qx2024", "moj K7M4QX",
        ]:
            with self.subTest(lozinka=lozinka):
                self.odbijena(lozinka, **kontekst)

    def test_dobre_lozinke_prolaze(self):
        kontekst = {"naziv": "Obitelj Horvat", "kod": "K7M4QX"}
        for lozinka in ["ruže u vrtu", "more i sol", "Marija1934Zagreb", "obitelj-probic", "plavi bicikl 7"]:
            with self.subTest(lozinka=lozinka):
                provjeri_snagu_lozinke_groba(lozinka, **kontekst)

    def test_poruka_je_na_hrvatskom_uz_obracanje_s_vi(self):
        with self.assertRaises(ValidationError) as greska:
            provjeri_snagu_lozinke_groba("123456")
        self.assertIn("Odaberite", greska.exception.messages[0])
        with self.assertRaises(ValidationError) as greska:
            provjeri_snagu_lozinke_groba("horvat", naziv="Obitelj Horvat")
        self.assertIn("naziv groba", greska.exception.messages[0])


class AktivacijaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        napravi_plocicu(napravi_seriju(), "K7M4QX")

    def setUp(self):
        self.client.post("/aktivacija/K7M4QX/", {"aktivacijski_kod": AKT_KOD})

    def test_cesta_lozinka_i_naziv_groba_se_odbijaju_u_aktivaciji(self):
        for lozinka in ("123456", "qwertz", "probic2024", "obitelj probić", "k7m4qx"):
            with self.subTest(lozinka=lozinka):
                odgovor = self.client.post(
                    "/aktivacija/K7M4QX/grob/", {**PODACI_GROBA, "lozinka": lozinka, "lozinka2": lozinka}
                )
                self.assertEqual(odgovor.status_code, 200)
                self.assertTrue(odgovor.context["forma"].has_error("lozinka"))
        self.assertEqual(Grob.objects.count(), 0)

    def test_dobra_lozinka_prolazi(self):
        odgovor = self.client.post("/aktivacija/K7M4QX/grob/", PODACI_GROBA)
        self.assertRedirects(odgovor, "/aktivacija/K7M4QX/pokojnik/")


class PostavkeVlasnikaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        napravi_plocicu(napravi_seriju(), "K7M4QX")
        cls.vlasnica = Korisnik.objects.create(username="unuka", email="unuka@example.com")

    def setUp(self):
        from aktivacija.servis import aktiviraj_plocicu
        from jezgra.models import Plocica

        self.grob, _ = aktiviraj_plocicu(
            Plocica.objects.get(kod="K7M4QX").pk,
            naziv="Obitelj Horvat",
            oznaka_grobnog_mjesta="A1",
            vlasnik_ime="Ivan Horvat",
            email="unuka@example.com",
            lozinka="ruze-u-vrtu",
        )
        self.client.force_login(self.vlasnica)

    def promijeni(self, lozinka):
        return self.client.post(
            "/vlasnik/K7M4QX/postavke/lozinka/", {"lozinka": lozinka, "lozinka2": lozinka}
        )

    def test_cesta_lozinka_naziv_i_kod_se_odbijaju(self):
        for lozinka in ("111111", "lozinka1", "Horvat2024", "K7M4QX"):
            with self.subTest(lozinka=lozinka):
                odgovor = self.promijeni(lozinka)
                self.assertEqual(odgovor.status_code, 400)
                self.assertTrue(odgovor.context["forma_lozinka"].has_error("lozinka"))
        self.grob.refresh_from_db()
        self.assertTrue(self.grob.provjeri_lozinku("ruze-u-vrtu"))

    def test_dobra_lozinka_prolazi(self):
        self.assertRedirects(self.promijeni("plavi bicikl 7"), "/vlasnik/K7M4QX/postavke/")
        self.grob.refresh_from_db()
        self.assertTrue(self.grob.provjeri_lozinku("plavi bicikl 7"))


class PostojeceLozinkeTest(TestCase):
    def test_postojeca_slaba_lozinka_i_dalje_otvara_grob(self):
        # Nova pravila vrijede samo kad se lozinka postavlja kroz formu, ne pri upisu na
        # zaključanom ekranu: grobovi sa starim lozinkama i dalje se otvaraju.
        from aktivacija.servis import aktiviraj_plocicu

        plocica = napravi_plocicu(napravi_seriju(), "K7M4QX")
        aktiviraj_plocicu(
            plocica.pk, naziv="Stari grob", oznaka_grobnog_mjesta="A1", vlasnik_ime="Netko",
            email="k@example.com", lozinka="123456",
        )
        self.assertTemplateUsed(self.client.get("/g/K7M4QX/"), "javno/zakljucano.html")
        self.client.post("/g/K7M4QX/", {"lozinka": "123456"})
        self.assertTemplateNotUsed(self.client.get("/g/K7M4QX/", follow=True), "javno/zakljucano.html")
