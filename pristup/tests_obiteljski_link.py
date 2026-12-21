"""Testovi obiteljskog linka i njegova poništavanja (P-23)."""

import re

from django.db import IntegrityError, transaction

from jezgra.models import Pokojnik
from korisnici.models import Korisnik
from pristup import kolacici
from pristup.models import ObiteljskiLink
from vlasnik.tests import VlasnickiDioBaza, napravi_grob


class ObiteljskiLinkTest(VlasnickiDioBaza):
    """Ana je kontakt za prijavu groba K7M4QX (pokojnica Marija Probić)."""

    def link(self):
        """Adresa trenutačnog linka, kako je vlasnik vidi u postavkama."""
        return self.client.get("/vlasnik/K7M4QX/postavke/").context["obiteljski_link"]

    def putanja(self, link):
        return link.removeprefix("http://testserver")

    def novi_preglednik(self):
        return self.client_class()

    def vidi_profil(self, preglednik) -> bool:
        return "Marija Probić" in preglednik.get("/g/K7M4QX/", follow=True).content.decode()

    def ponisti(self):
        return self.client.post("/vlasnik/K7M4QX/postavke/obiteljski-link/ponisti/")

    # --- postavke ------------------------------------------------------------

    def test_postavke_prikazuju_link_koji_nastaje_pri_prvom_otvaranju(self):
        self.assertFalse(ObiteljskiLink.objects.exists())
        odgovor = self.client.get("/vlasnik/K7M4QX/postavke/")
        link = ObiteljskiLink.objects.get(grob=self.grob)
        self.assertTrue(link.aktivan)
        adresa = f"http://testserver/g/K7M4QX/o/{link.token}/"
        self.assertEqual(odgovor.context["obiteljski_link"], adresa)
        self.assertContains(odgovor, adresa)
        self.assertContains(odgovor, "Šaljite ga samo obitelji.")
        self.assertContains(odgovor, "js/obiteljski_link.js")
        # Ponovno otvaranje ne stvara novi link.
        self.assertEqual(self.link(), adresa)
        self.assertEqual(ObiteljskiLink.objects.count(), 1)

    def test_token_ima_najmanje_43_znaka(self):
        self.link()
        self.assertGreaterEqual(len(ObiteljskiLink.objects.get().token), 43)

    def test_grob_ne_moze_imati_dva_aktivna_linka(self):
        ObiteljskiLink.objects.create(grob=self.grob)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ObiteljskiLink.objects.create(grob=self.grob)
        ObiteljskiLink.objects.create(grob=self.grob, aktivan=False)  # poništenih smije biti više

    # --- ulaz linkom ---------------------------------------------------------

    def test_link_u_novom_pregledniku_daje_pristup_bez_lozinke(self):
        preglednik = self.novi_preglednik()
        self.assertFalse(self.vidi_profil(preglednik))
        odgovor = preglednik.get(self.putanja(self.link()))
        # Token nestaje iz adresne trake: preusmjeravanje na adresu groba.
        self.assertRedirects(odgovor, "/g/K7M4QX/", fetch_redirect_response=False)
        self.assertNotIn("/o/", odgovor["Location"])
        self.assertIn("no-store", odgovor["Cache-Control"])
        self.assertTrue(self.vidi_profil(preglednik))

    def test_kolacic_pamti_link_kojim_se_uslo(self):
        preglednik = self.novi_preglednik()
        odgovor = preglednik.get(self.putanja(self.link()))
        link = ObiteljskiLink.objects.get()
        kolacic = odgovor.cookies[kolacici.naziv(self.grob)]
        self.assertTrue(kolacic["httponly"])
        self.assertNotIn(link.token, kolacic.value)  # u kolačiću je ID linka, ne token
        self.assertIn(f":{link.pk}:", kolacic.value)

    def test_ponistavanje_oduzima_pristup_a_novi_link_radi(self):
        stari = self.link()
        preglednik = self.novi_preglednik()
        preglednik.get(self.putanja(stari))
        self.assertTrue(self.vidi_profil(preglednik))

        self.assertRedirects(
            self.ponisti(), "/vlasnik/K7M4QX/postavke/#obiteljski-link", fetch_redirect_response=False
        )
        # Isti preglednik ponovno vidi zaključani ekran.
        odgovor = preglednik.get("/g/K7M4QX/", follow=True)
        self.assertTemplateUsed(odgovor, "javno/zakljucano.html")
        self.assertNotContains(odgovor, "Marija Probić")

        # Stari link ne radi i to jasno kaže.
        odgovor = self.novi_preglednik().get(self.putanja(stari))
        self.assertTemplateUsed(odgovor, "javno/zakljucano.html")
        self.assertContains(odgovor, "Ovaj link više ne vrijedi.")
        self.assertNotContains(odgovor, "Marija Probić")

        novi = self.link()
        self.assertNotEqual(novi, stari)
        preglednik.get(self.putanja(novi))
        self.assertTrue(self.vidi_profil(preglednik))

        poniseni = ObiteljskiLink.objects.get(aktivan=False)
        self.assertIsNotNone(poniseni.ponisteno_u)
        self.assertEqual(ObiteljskiLink.objects.filter(grob=self.grob, aktivan=True).count(), 1)

    def test_ponistavanje_ne_odjavljuje_one_koji_su_upisali_lozinku(self):
        preglednik = self.novi_preglednik()
        preglednik.post("/g/K7M4QX/", {"lozinka": "stara-lozinka"})
        preglednik.get(self.putanja(self.link()))  # isti uređaj kasnije otvori i link
        self.ponisti()
        self.assertTrue(self.vidi_profil(preglednik))

    def test_lozinka_upisana_na_ekranu_starog_linka_otvara_grob(self):
        stari = self.putanja(self.link())
        self.ponisti()
        preglednik = self.novi_preglednik()
        odgovor = preglednik.post(stari, {"lozinka": "stara-lozinka"}, follow=True)
        self.assertEqual(odgovor.redirect_chain[-1][0], f"/g/K7M4QX/{self.pokojnik.pk}/")
        self.assertContains(odgovor, "Marija Probić")

    def test_link_jednog_groba_ne_otvara_drugi_grob(self):
        tudji = ObiteljskiLink.objects.create(grob=self.borisov_grob)
        odgovor = self.novi_preglednik().get(f"/g/K7M4QX/o/{tudji.token}/")
        self.assertContains(odgovor, "Ovaj link više ne vrijedi.")
        self.assertNotIn(kolacici.naziv(self.grob), odgovor.cookies)

    def test_izmisljen_token_i_nepostojeci_grob(self):
        preglednik = self.novi_preglednik()
        odgovor = preglednik.get("/g/K7M4QX/o/" + "A" * 43 + "/")
        self.assertContains(odgovor, "Ovaj link više ne vrijedi.")
        # Nepostojeća pločica izgleda isto kao /g/<KOD>/ za nepostojeću pločicu.
        nepostojeci = preglednik.get("/g/ZZZZZ9/o/" + "A" * 43 + "/")
        self.assertTemplateUsed(nepostojeci, "aktivacija/unos_koda.html")
        bez_tokena = lambda odgovor: re.sub(r'[A-Za-z0-9]{64}', "", odgovor.content.decode())  # noqa: E731
        self.assertEqual(bez_tokena(nepostojeci), bez_tokena(preglednik.get("/g/ZZZZZ9/")))  # CSRF je drukčiji

    def test_neispravan_oblik_tokena_vraca_404(self):
        for token in ("kratko", "A" * 65, "A" * 42 + "%2F"):
            with self.subTest(token=token):
                self.assertEqual(self.client.get(f"/g/K7M4QX/o/{token}/").status_code, 404)

    def test_tko_vec_ima_pristup_s_nevazecim_linkom_ide_na_grob(self):
        # Ana je kontakt za prijavu, pa joj nevažeći link ne smeta.
        odgovor = self.client.get("/g/K7M4QX/o/" + "A" * 43 + "/")
        self.assertRedirects(odgovor, "/g/K7M4QX/", fetch_redirect_response=False)


class ObiteljskiLinkVlasnikTest(VlasnickiDioBaza):
    def test_drugi_korisnik_ne_moze_ponistiti_tudji_link(self):
        link = ObiteljskiLink.objects.create(grob=self.borisov_grob)
        odgovor = self.client.post("/vlasnik/AB2CD3/postavke/obiteljski-link/ponisti/")
        self.assertEqual(odgovor.status_code, 404)
        link.refresh_from_db()
        self.assertTrue(link.aktivan)

    def test_ponistavanje_ne_dira_linkove_drugih_grobova(self):
        drugi = napravi_grob("DR2GB3", self.ana, naziv="Obitelj Horvat")
        Pokojnik.objects.create(grob=drugi, ime="Ivka", prezime="Horvat")
        link_drugog = ObiteljskiLink.objects.create(grob=drugi)
        self.client.post("/vlasnik/K7M4QX/postavke/obiteljski-link/ponisti/")
        link_drugog.refresh_from_db()
        self.assertTrue(link_drugog.aktivan)

    def test_superuser_vidi_link_u_postavkama(self):
        admin = Korisnik.objects.create(username="admin", email="admin@example.com", is_superuser=True)
        self.client.force_login(admin)
        self.assertIn("/g/AB2CD3/o/", self.client.get("/vlasnik/AB2CD3/postavke/").context["obiteljski_link"])
