"""Knjiga sjećanja s odobravanjem (P-33)."""

import threading
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.db import connection
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from jezgra.models import Grob, Pokojnik
from knjiga.models import PorukaSjecanja
from knjiga.views import obavijesti_vlasnika
from korisnici.models import Korisnik
from pristup.models import NeuspjeliPokusaj
from vlasnik.tests import napravi_grob

HTMX = {"HTTP_HX_REQUEST": "true"}
XSS = "<script>alert(1)</script>"


class KnjigaBaza(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = Korisnik.objects.create(username="ana", email="ana@example.com")
        cls.boris = Korisnik.objects.create(username="boris", email="boris@example.com")
        cls.grob = napravi_grob("K7M4QX", cls.ana)
        cls.pokojnik = Pokojnik.objects.create(grob=cls.grob, ime="Marija", prezime="Probić")
        cls.borisov_grob = napravi_grob("AB2CD3", cls.boris, naziv="Obitelj Primjerić")
        cls.borisov_pokojnik = Pokojnik.objects.create(grob=cls.borisov_grob, ime="Ivan", prezime="Primjerić")

    def posjetitelj(self, kod="K7M4QX"):
        """Novi uređaj koji je upisao lozinku groba."""
        uredjaj = self.client_class()
        uredjaj.post(f"/g/{kod}/", {"lozinka": "stara-lozinka"})
        return uredjaj

    def posalji(self, uredjaj, ime="Susjeda Ivka", tekst="Počivala u miru.", **dodatno):
        adresa = f"/g/K7M4QX/{self.pokojnik.pk}/knjiga/"
        return uredjaj.post(adresa, {"ime_autora": ime, "tekst": tekst, "web_stranica": ""}, **dodatno)

    def profil(self, uredjaj):
        return uredjaj.get(f"/g/K7M4QX/{self.pokojnik.pk}/")


class SlanjePorukeTest(KnjigaBaza):
    def test_poruka_se_vidi_tek_nakon_odobrenja(self):
        uredjaj = self.posjetitelj()
        odgovor = self.posalji(uredjaj, tekst="Hvala za sve, teta Marija.", **HTMX)
        self.assertContains(odgovor, "Hvala. Poruka će biti vidljiva kad je obitelj odobri.")
        poruka = PorukaSjecanja.objects.get()
        self.assertEqual(poruka.status, PorukaSjecanja.Status.NA_CEKANJU)
        self.assertNotContains(self.profil(uredjaj), "Hvala za sve, teta Marija.")

        self.client.force_login(self.ana)
        self.client.post(f"/vlasnik/K7M4QX/knjiga/{poruka.pk}/odobri/")
        poruka.refresh_from_db()
        self.assertEqual(poruka.status, PorukaSjecanja.Status.ODOBRENA)
        self.assertIsNotNone(poruka.odluceno_u)
        self.assertContains(self.profil(uredjaj), "Hvala za sve, teta Marija.")

    def test_script_se_prikazuje_kao_obican_tekst(self):
        PorukaSjecanja.objects.create(
            pokojnik=self.pokojnik, ime_autora=XSS, tekst=f"{XSS}\ndrugi red", status="odobrena"
        )
        odgovor = self.profil(self.posjetitelj())
        self.assertNotContains(odgovor, XSS)
        self.assertContains(odgovor, "&lt;script&gt;alert(1)&lt;/script&gt;<br>drugi red")

        self.client.force_login(self.ana)
        PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora="x", tekst=XSS)
        vlasnik = self.client.get("/vlasnik/K7M4QX/knjiga/")
        self.assertNotContains(vlasnik, XSS)
        self.assertContains(vlasnik, "&lt;script&gt;")

    def test_bez_pristupa_nema_slanja_ni_izravnim_postom(self):
        odgovor = self.posalji(self.client_class())
        self.assertEqual(odgovor.status_code, 404)
        # Pristup drugom grobu ne vrijedi za ovaj.
        self.assertEqual(self.posalji(self.posjetitelj("AB2CD3")).status_code, 404)
        self.assertFalse(PorukaSjecanja.objects.exists())

    def test_pokojnik_iz_drugog_groba_je_404(self):
        uredjaj = self.posjetitelj()
        odgovor = uredjaj.post(
            f"/g/K7M4QX/{self.borisov_pokojnik.pk}/knjiga/", {"ime_autora": "A", "tekst": "B"}
        )
        self.assertEqual(odgovor.status_code, 404)
        self.assertFalse(PorukaSjecanja.objects.exists())

    def test_get_nije_dopusten(self):
        self.assertEqual(self.posjetitelj().get(f"/g/K7M4QX/{self.pokojnik.pk}/knjiga/").status_code, 405)

    def test_vlasnik_i_javni_grob_mogu_pisati(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.posalji(self.client).status_code, 200)
        Grob.objects.filter(pk=self.grob.pk).update(javni_prikaz=True)
        self.assertEqual(self.posalji(self.client_class()).status_code, 200)
        self.assertEqual(PorukaSjecanja.objects.count(), 2)

    def test_greske_forme(self):
        uredjaj = self.posjetitelj()
        odgovor = self.posalji(uredjaj, ime="", tekst="x" * 2001, **HTMX)
        self.assertEqual(odgovor.status_code, 200)  # HTMX ne umeće odgovore 4xx
        self.assertContains(odgovor, 'id="knjiga-forma"')
        self.assertContains(odgovor, "role=\"alert\"")
        self.assertEqual(self.posalji(uredjaj, ime="x" * 101).status_code, 400)
        self.assertEqual(self.posalji(uredjaj, tekst="   ").status_code, 400)
        self.assertFalse(PorukaSjecanja.objects.exists())

    def test_bez_htmx_a_radi_obicna_forma(self):
        odgovor = self.posalji(self.posjetitelj())
        self.assertEqual(odgovor.status_code, 200)
        self.assertTemplateUsed(odgovor, "javno/knjiga_poruka.html")
        self.assertContains(odgovor, "Hvala. Poruka će biti vidljiva")
        self.assertContains(odgovor, f"/g/K7M4QX/{self.pokojnik.pk}/")

    def test_mamac_ne_sprema_poruku_ali_odgovor_je_isti(self):
        uredjaj = self.posjetitelj()
        odgovor = uredjaj.post(
            f"/g/K7M4QX/{self.pokojnik.pk}/knjiga/",
            {"ime_autora": "Robot", "tekst": "Kupite!", "web_stranica": "http://spam.example.com"},
            **HTMX,
        )
        self.assertContains(odgovor, "Hvala. Poruka će biti vidljiva")
        self.assertFalse(PorukaSjecanja.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_najvise_pet_poruka_po_ip_adresi_na_sat(self):
        uredjaj = self.posjetitelj()
        for _ in range(5):
            self.assertEqual(self.posalji(uredjaj).status_code, 200)
        self.assertEqual(self.posalji(uredjaj).status_code, 429)
        odgovor = self.posalji(uredjaj, **HTMX)
        self.assertEqual(odgovor.status_code, 200)
        self.assertContains(odgovor, "Poslali ste previše poruka")
        # Granica vrijedi i za drugi grob s iste adrese.
        self.assertEqual(
            self.posjetitelj("AB2CD3")
            .post(f"/g/AB2CD3/{self.borisov_pokojnik.pk}/knjiga/", {"ime_autora": "A", "tekst": "B"})
            .status_code,
            429,
        )
        self.assertEqual(PorukaSjecanja.objects.count(), 5)
        # Nakon sat vremena opet se smije.
        NeuspjeliPokusaj.objects.update(vrijeme=timezone.now() - timedelta(minutes=61))
        self.assertEqual(self.posalji(uredjaj).status_code, 200)

    def test_profil_prikazuje_samo_odobrene_i_neskrivene_od_najnovije(self):
        Status = PorukaSjecanja.Status
        for ime, status, skrivena in [
            ("Starija", Status.ODOBRENA, False),
            ("Novija", Status.ODOBRENA, False),
            ("Na čekanju", Status.NA_CEKANJU, False),
            ("Odbijena", Status.ODBIJENA, False),
            ("Sakrivena", Status.ODOBRENA, True),
        ]:
            PorukaSjecanja.objects.create(
                pokojnik=self.pokojnik, ime_autora=ime, tekst=f"tekst {ime}", status=status, skrivena=skrivena
            )
        poruke = list(self.profil(self.posjetitelj()).context["knjiga"]["poruke"])
        self.assertEqual([p.ime_autora for p in poruke], ["Novija", "Starija"])

    def test_broj_upita_ne_raste_s_brojem_poruka(self):
        from django.db import connection as veza
        from django.test.utils import CaptureQueriesContext

        uredjaj = self.posjetitelj()
        with CaptureQueriesContext(veza) as bez_poruka:
            self.profil(uredjaj)
        for i in range(5):
            PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora=f"A{i}", tekst="x", status="odobrena")
        with CaptureQueriesContext(veza) as s_porukama:
            self.profil(uredjaj)
        self.assertEqual(len(s_porukama), len(bez_poruka))


class ObavijestVlasnikuTest(KnjigaBaza):
    def test_jedan_email_na_sat(self):
        uredjaj = self.posjetitelj()
        self.posalji(uredjaj, ime="Prva", tekst="Prva poruka")
        self.posalji(uredjaj, ime="Druga", tekst="Druga poruka")
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["ana@example.com"])
        self.assertIn("Prva", email.body)
        self.assertIn("http://testserver/vlasnik/K7M4QX/knjiga/", email.body)

        Grob.objects.filter(pk=self.grob.pk).update(
            zadnja_obavijest_poruka=timezone.now() - timedelta(minutes=61)
        )
        self.posalji(uredjaj, ime="Treća", tekst="Treća poruka")
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Treća", mail.outbox[1].body)

    def test_zastarjeli_objekt_groba_ne_salje_drugi_email(self):
        """Dvije istovremene poruke: obje imaju grob učitan prije prvog slanja."""
        grob_a = Grob.objects.get(pk=self.grob.pk)
        grob_b = Grob.objects.get(pk=self.grob.pk)
        poruka = PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora="A", tekst="B")
        zahtjev = mock.Mock(build_absolute_uri=lambda put: f"http://testserver{put}")
        self.assertTrue(obavijesti_vlasnika(zahtjev, grob_a, poruka))
        self.assertFalse(obavijesti_vlasnika(zahtjev, grob_b, poruka))
        self.assertEqual(len(mail.outbox), 1)

    def test_greska_pri_slanju_ne_rusi_zahtjev(self):
        with (
            mock.patch("knjiga.views.send_mail", side_effect=OSError("SMTP ne radi")),
            self.assertLogs("knjiga.views", "ERROR"),
        ):
            odgovor = self.posalji(self.posjetitelj(), **HTMX)
        self.assertContains(odgovor, "Hvala.")
        self.assertEqual(PorukaSjecanja.objects.count(), 1)

    def test_email_ne_sadrzi_html_escapiranje(self):
        self.posalji(self.posjetitelj(), ime="Ivo & Ana", tekst="<3 uvijek")
        self.assertIn("Ivo & Ana", mail.outbox[0].body)
        self.assertIn("<3 uvijek", mail.outbox[0].body)


@skipUnlessDBFeature("has_select_for_update")
class IstovremenaObavijestTest(TransactionTestCase):
    """Dvije poruke u istom trenutku: vlasnik dobiva samo jedan e-mail (P-33)."""

    def test_dvije_niti_jedan_email(self):
        ana = Korisnik.objects.create(username="ana", email="ana@example.com")
        grob = napravi_grob("K7M4QX", ana)
        pokojnik = Pokojnik.objects.create(grob=grob, ime="Marija", prezime="Probić")
        zahtjev = mock.Mock(build_absolute_uri=lambda put: f"http://testserver{put}")
        start = threading.Barrier(2)
        ishodi = []

        def posalji(broj):
            try:
                svoj_grob = Grob.objects.select_related("plocica", "kontakt_za_prijavu").get(pk=grob.pk)
                poruka = PorukaSjecanja.objects.create(pokojnik=pokojnik, ime_autora=f"A{broj}", tekst="B")
                start.wait(timeout=10)
                ishodi.append(obavijesti_vlasnika(zahtjev, svoj_grob, poruka))
            finally:
                connection.close()

        niti = [threading.Thread(target=posalji, args=(broj,)) for broj in (1, 2)]
        for nit in niti:
            nit.start()
        for nit in niti:
            nit.join(timeout=30)

        self.assertEqual(sorted(ishodi), [False, True])
        self.assertEqual(len(mail.outbox), 1)


class VlasnickaKnjigaTest(KnjigaBaza):
    def setUp(self):
        self.client.force_login(self.ana)
        self.poruka = PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora="Ivka", tekst="Mir")

    def test_popis_na_cekanju_i_odobrenih(self):
        odobrena = PorukaSjecanja.objects.create(
            pokojnik=self.pokojnik, ime_autora="Odobrena", tekst="x", status="odobrena"
        )
        PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora="Sakrivena", tekst="x", skrivena=True)
        PorukaSjecanja.objects.create(
            pokojnik=self.borisov_pokojnik, ime_autora="Borisova", tekst="x"
        )
        odgovor = self.client.get("/vlasnik/K7M4QX/knjiga/")
        self.assertEqual(list(odgovor.context["na_cekanju"]), [self.poruka])
        self.assertEqual(list(odgovor.context["odobrene"]), [odobrena])
        self.assertNotContains(odgovor, "Sakrivena")
        self.assertNotContains(odgovor, "Borisova")
        self.assertContains(odgovor, f'id="poruka-{self.poruka.pk}"')
        self.assertContains(odgovor, f'hx-post="/vlasnik/K7M4QX/knjiga/{self.poruka.pk}/odobri/"')

    def test_htmx_odobri_vraca_redak(self):
        odgovor = self.client.post(f"/vlasnik/K7M4QX/knjiga/{self.poruka.pk}/odobri/", **HTMX)
        self.assertTemplateUsed(odgovor, "vlasnik/_poruka_redak.html")
        self.assertContains(odgovor, "Objavljeno na profilu.")
        self.assertContains(odgovor, "/ukloni/")

    def test_odbij_i_ukloni(self):
        odgovor = self.client.post(f"/vlasnik/K7M4QX/knjiga/{self.poruka.pk}/odbij/")
        self.assertRedirects(odgovor, "/vlasnik/K7M4QX/knjiga/")
        self.poruka.refresh_from_db()
        self.assertEqual(self.poruka.status, PorukaSjecanja.Status.ODBIJENA)
        # Odbijena poruka ne može se naknadno odobriti starim gumbom.
        self.client.post(f"/vlasnik/K7M4QX/knjiga/{self.poruka.pk}/odobri/")
        self.poruka.refresh_from_db()
        self.assertEqual(self.poruka.status, PorukaSjecanja.Status.ODBIJENA)

        odobrena = PorukaSjecanja.objects.create(
            pokojnik=self.pokojnik, ime_autora="Odobrena", tekst="Vidljiva poruka", status="odobrena"
        )
        uredjaj = self.posjetitelj()
        self.assertContains(self.profil(uredjaj), "Vidljiva poruka")
        self.client.post(f"/vlasnik/K7M4QX/knjiga/{odobrena.pk}/ukloni/")
        self.assertNotContains(self.profil(uredjaj), "Vidljiva poruka")

    def test_tudji_korisnik_ne_moze_odobriti(self):
        self.client.force_login(self.boris)
        for adresa in (
            f"/vlasnik/K7M4QX/knjiga/{self.poruka.pk}/odobri/",
            # vlastiti grob, tuđa poruka
            f"/vlasnik/AB2CD3/knjiga/{self.poruka.pk}/odobri/",
        ):
            with self.subTest(adresa=adresa):
                self.assertEqual(self.client.post(adresa).status_code, 404)
        self.assertEqual(self.client.get("/vlasnik/K7M4QX/knjiga/").status_code, 404)
        self.poruka.refresh_from_db()
        self.assertEqual(self.poruka.status, PorukaSjecanja.Status.NA_CEKANJU)

    def test_poruku_koju_smo_sakrili_vlasnik_ne_moze_vratiti(self):
        PorukaSjecanja.objects.filter(pk=self.poruka.pk).update(skrivena=True, status="odobrena")
        for radnja in ("odobri", "odbij", "ukloni"):
            with self.subTest(radnja=radnja):
                odgovor = self.client.post(f"/vlasnik/K7M4QX/knjiga/{self.poruka.pk}/{radnja}/")
                self.assertEqual(odgovor.status_code, 404)
        self.poruka.refresh_from_db()
        self.assertTrue(self.poruka.skrivena)
