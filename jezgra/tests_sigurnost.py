"""Sigurnosni pregled (docs/sigurnosni_pregled.md): prijava u administraciju.

S-2: /admin/login/ nije imao ograničenje pokušaja, a superuser vidi sav sadržaj
svih grobova i pokreće izvoze. Sada vrijede iste granice kao drugdje
(pristup.ogranicenja, OGRANICENJA_POKUSAJA["admin"]).
"""

from django.conf import settings
from django.test import TestCase

from korisnici.models import Korisnik
from pristup.models import NeuspjeliPokusaj

URL = "/admin/login/"


class PrijavaAdministratoraTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Korisnik.objects.create_superuser("admin-test", "admin-test@example.com", "tocna-lozinka-123")

    def pokusaj(self, lozinka, korisnik="admin-test", **zaglavlja):
        return self.client.post(
            URL, {"username": korisnik, "password": lozinka, "next": "/admin/"}, **zaglavlja
        )

    def test_tocna_lozinka_prijavljuje(self):
        odgovor = self.pokusaj("tocna-lozinka-123")
        self.assertRedirects(odgovor, "/admin/", fetch_redirect_response=False)
        self.assertEqual(NeuspjeliPokusaj.objects.count(), 0)

    def test_nakon_pet_pogresnih_ni_tocna_lozinka_ne_prolazi(self):
        najvise, _ = settings.OGRANICENJA_POKUSAJA["admin"]["po_ip"]
        for _i in range(najvise):
            self.assertEqual(self.pokusaj("pogresna").status_code, 200)
        odgovor = self.pokusaj("tocna-lozinka-123")
        self.assertEqual(odgovor.status_code, 429)
        self.assertTemplateUsed(odgovor, "greske/zakljucano.html")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_neuspjeh_se_biljezi_bez_korisnickog_imena(self):
        self.pokusaj("pogresna")
        pokusaj = NeuspjeliPokusaj.objects.get()
        self.assertEqual(pokusaj.vrsta, NeuspjeliPokusaj.Vrsta.ADMIN)
        self.assertNotIn("admin-test", pokusaj.cilj)

    def test_blokada_s_jedne_adrese_ne_blokira_drugu(self):
        najvise, _ = settings.OGRANICENJA_POKUSAJA["admin"]["po_ip"]
        for _i in range(najvise):
            self.pokusaj("pogresna", REMOTE_ADDR="203.0.113.5")
        odgovor = self.pokusaj("tocna-lozinka-123", REMOTE_ADDR="203.0.113.6")
        self.assertEqual(odgovor.status_code, 302)

    def test_s_jedne_adrese_ograniceno_i_po_raznim_imenima(self):
        najvise, _ = settings.OGRANICENJA_POKUSAJA["admin"]["po_ip_ukupno"]
        for broj in range(najvise):
            self.pokusaj("pogresna", korisnik=f"netko-{broj}")
        self.assertEqual(self.pokusaj("tocna-lozinka-123").status_code, 429)

    def test_lozinka_ne_ide_u_izvjestaj_o_gresci(self):
        osjetljivo = self.pokusaj("pogresna").wsgi_request.sensitive_post_parameters
        self.assertTrue(osjetljivo == "__ALL__" or "password" in osjetljivo)

    def test_get_i_odjava_rade_kao_prije(self):
        self.assertEqual(self.client.get(URL).status_code, 200)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
