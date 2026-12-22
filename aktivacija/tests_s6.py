"""Sigurnosni pregled, S-6: korak 2 aktivacije ne otkriva postoji li račun.

Tko ima aktivacijski kod, po poruci ni ishodu koraka 2 ne smije doznati je li
upisana adresa nova, postojeći račun, administrator ili isključen račun.
"""

import re

from django.core import mail
from django.test import TestCase

from aktivacija.servis import KONTAKT_NA_CEKANJU
from aktivacija.tests import AKT_KOD, PODACI_GROBA, napravi_plocicu, napravi_seriju
from jezgra.models import Grob, Plocica
from korisnici.models import Korisnik
from pristup.models import NeuspjeliPokusaj

URL_KORAK2 = "/aktivacija/K7M4QX/grob/"


def bez_csrf(html: str) -> str:
    html = re.sub(r'name="csrfmiddlewaretoken" value="[^"]+"', "", html)
    return re.sub(r'"X-CSRFToken": "[^"]+"', "", html)


class IstiIshodZaSveAdreseTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.serija = napravi_seriju()
        Korisnik.objects.create(username="postojeci", email="postojeci@example.com")
        Korisnik.objects.create(username="admin", email="admin@example.com", is_staff=True, is_superuser=True)
        Korisnik.objects.create(username="osoblje", email="osoblje@example.com", is_staff=True)
        Korisnik.objects.create(username="stari", email="stari@example.com", is_active=False)
        # Korisničko ime jednako upisanoj adresi, ali s drugom e-mail adresom.
        Korisnik.objects.create(username="zauzeto@example.com", email="druga@example.com")

    def prodji_carobnjak(self, email):
        """Vraća (odgovor koraka 2, HTML završnog ekrana) za novu pločicu i novi preglednik."""
        self.broj = getattr(self, "broj", 0) + 1
        kod = f"K7M4Q{self.broj + 1}"
        napravi_plocicu(self.serija, kod)
        self.client = self.client_class()
        self.client.post(f"/aktivacija/{kod}/", {"aktivacijski_kod": AKT_KOD})
        mail.outbox = []
        odgovor = self.client.post(f"/aktivacija/{kod}/grob/", {**PODACI_GROBA, "email": email})
        self.assertRedirects(odgovor, f"/aktivacija/{kod}/pokojnik/")
        self.assertEqual(self.client.get(f"/aktivacija/{kod}/pokojnik/").status_code, 200)
        gotovo = self.client.get(f"/aktivacija/{kod}/gotovo/")
        self.assertEqual(gotovo.status_code, 200)
        self.grob = Grob.objects.get(plocica__kod=kod)
        return bez_csrf(gotovo.content.decode()).replace(email, "ADRESA").replace(kod, "KOD")

    def test_poruka_i_ishod_su_isti_za_sve_vrste_adresa(self):
        adrese = [
            "nova@example.com",
            "postojeci@example.com",
            "admin@example.com",
            "osoblje@example.com",
            "stari@example.com",
            "zauzeto@example.com",
        ]
        zavrsni_ekrani = set()
        for email in adrese:
            with self.subTest(email=email):
                gotovo = self.prodji_carobnjak(email)
                self.assertNotIn("_auth_user_id", self.client.session)  # nitko nije prijavljen
                self.assertEqual(self.grob.plocica.status, Plocica.Status.AKTIVIRANA)
                # Dobrodošlica ide na upisanu adresu u svim slučajevima.
                self.assertEqual([p.to for p in mail.outbox], [[email]])
                self.assertNotIn("Uredi sadržaj", gotovo)
                self.assertNotIn(KONTAKT_NA_CEKANJU, gotovo)
                zavrsni_ekrani.add(gotovo)
        self.assertEqual(len(zavrsni_ekrani), 1)

    def test_administrator_ni_iskljucen_racun_ne_postaju_kontakt(self):
        for email in ("admin@example.com", "osoblje@example.com", "stari@example.com", "zauzeto@example.com"):
            with self.subTest(email=email), self.assertLogs("aktivacija.servis", level="WARNING"):
                self.prodji_carobnjak(email)
                grob = self.grob
                kontakt = grob.kontakt_za_prijavu
                self.assertEqual(kontakt.email, KONTAKT_NA_CEKANJU)
                self.assertFalse(kontakt.is_active)
                self.assertFalse(kontakt.is_staff or kontakt.is_superuser)
                self.assertFalse(kontakt.has_usable_password())
                self.assertIn(email, grob.napomena)  # administrator vidi koju je adresu osoba upisala

    def test_kontakt_na_cekanju_ne_moze_dobiti_link_za_prijavu(self):
        self.prodji_carobnjak("admin@example.com")
        mail.outbox = []
        self.client.post("/vlasnik/prijava/", {"email": KONTAKT_NA_CEKANJU})
        self.assertEqual(mail.outbox, [])

    def test_upisana_adresa_kontakta_na_cekanju_ide_na_isti_kontakt(self):
        self.prodji_carobnjak(KONTAKT_NA_CEKANJU)
        self.assertEqual(Korisnik.objects.filter(email=KONTAKT_NA_CEKANJU).count(), 1)
        self.assertFalse(Korisnik.objects.get(email=KONTAKT_NA_CEKANJU).is_active)


class BezPrijaveNakonAktivacijeTest(TestCase):
    """Nakon koraka 2 nitko se ne prijavljuje: prijava je samo linkom iz e-maila."""

    @classmethod
    def setUpTestData(cls):
        napravi_plocicu(napravi_seriju(), "K7M4QX")

    def setUp(self):
        self.client.post("/aktivacija/K7M4QX/", {"aktivacijski_kod": AKT_KOD})

    def test_novi_racun_nije_prijavljen_ali_moze_dovrsiti_carobnjak(self):
        self.client.post(URL_KORAK2, PODACI_GROBA)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/vlasnik/").status_code, 302)
        self.assertRedirects(
            self.client.post("/aktivacija/K7M4QX/pokojnik/", {"ime": "Ana", "prezime": "Probić"}),
            "/aktivacija/K7M4QX/slike/",
        )

    def test_zavrsni_ekran_nudi_link_za_prijavu_na_upisanu_adresu(self):
        self.client.post(URL_KORAK2, PODACI_GROBA)
        gotovo = self.client.get("/aktivacija/K7M4QX/gotovo/")
        self.assertContains(gotovo, 'action="/vlasnik/prijava/"')
        self.assertContains(gotovo, 'value="unuka@example.com"')
        mail.outbox = []
        self.assertRedirects(
            self.client.post("/vlasnik/prijava/", {"email": "unuka@example.com"}), "/vlasnik/prijava/poslano/"
        )
        self.assertIn("/vlasnik/potvrda/?sesame=", mail.outbox[0].body)

    def test_postojeci_racun_ostaje_prijavljen_na_svojim_uredjajima(self):
        # Upis tuđe adrese više ne odjavljuje tog korisnika (prije: nova neupotrebljiva lozinka).
        vlasnica = Korisnik(username="unuka@example.com", email="unuka@example.com")
        vlasnica.set_unusable_password()
        vlasnica.save()
        njezin_mobitel = self.client_class()
        njezin_mobitel.force_login(vlasnica)

        self.client.post(URL_KORAK2, PODACI_GROBA)
        self.assertEqual(Grob.objects.get().kontakt_za_prijavu, vlasnica)
        self.assertEqual(njezin_mobitel.get("/vlasnik/").status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_prijavljeni_korisnik_ostaje_svoj_kad_upise_drugu_adresu(self):
        prijavljeni = Korisnik.objects.create(username="netko", email="netko@example.com")
        self.client.force_login(prijavljeni)
        self.client.post("/aktivacija/K7M4QX/", {"aktivacijski_kod": AKT_KOD})
        self.client.post(URL_KORAK2, PODACI_GROBA)  # nova adresa unuka@example.com
        self.assertEqual(int(self.client.session["_auth_user_id"]), prijavljeni.pk)
        self.assertNotContains(self.client.get("/aktivacija/K7M4QX/gotovo/"), "Uredi sadržaj")


class OgranicenjeKoraka2Test(TestCase):
    @classmethod
    def setUpTestData(cls):
        napravi_plocicu(napravi_seriju(), "K7M4QX")

    def posalji(self, ip, **izmjene):
        return self.client.post(URL_KORAK2, {**PODACI_GROBA, **izmjene}, REMOTE_ADDR=ip)

    def setUp(self):
        self.client.post("/aktivacija/K7M4QX/", {"aktivacijski_kod": AKT_KOD}, REMOTE_ADDR="192.0.2.1")

    def test_svako_slanje_koraka_2_se_broji(self):
        self.posalji("192.0.2.1", lozinka2="nesto-drugo")
        self.assertEqual(
            NeuspjeliPokusaj.objects.filter(vrsta=NeuspjeliPokusaj.Vrsta.AKTIVACIJA_KORAK2, cilj="K7M4QX").count(), 1
        )

    def test_jedanaesto_slanje_s_iste_adrese_u_satu_je_blokirano(self):
        for _ in range(10):
            self.assertEqual(self.posalji("192.0.2.1", lozinka2="nesto-drugo").status_code, 200)
        odgovor = self.posalji("192.0.2.1")
        self.assertEqual(odgovor.status_code, 429)
        self.assertTemplateUsed(odgovor, "greske/zakljucano.html")
        self.assertEqual(Grob.objects.count(), 0)  # ni ispravni podaci za vrijeme blokade ne prolaze

    def test_dvadeset_slanja_za_istu_plocicu_s_raznih_adresa_blokira(self):
        for broj in range(20):
            self.posalji(f"192.0.2.{100 + broj}", lozinka2="nesto-drugo")
        self.assertEqual(self.posalji("192.0.2.250").status_code, 429)
        self.assertEqual(Grob.objects.count(), 0)

    def test_get_se_ne_broji(self):
        for _ in range(15):
            self.client.get(URL_KORAK2, REMOTE_ADDR="192.0.2.1")
        self.assertRedirects(self.posalji("192.0.2.1"), "/aktivacija/K7M4QX/pokojnik/")
