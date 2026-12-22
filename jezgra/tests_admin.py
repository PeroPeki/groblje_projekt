"""P-35: administracija (pretraga, stupci, promjena kontakta, ponovna obrada, ulaz u tuđi grob)."""

import json
from unittest import mock

from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from jezgra.models import Pokojnik
from korisnici.models import Korisnik
from mediji.models import Medij
from mediji.tests.pomocno import DATOTEKE, PrivremeniMediji, napravi_grob

POPIS = "/admin/jezgra/grob/"


def napravi_admina(**polja):
    polja = {"is_staff": True, "is_superuser": True, **polja}
    return Korisnik.objects.create(username="admin", email="admin@example.com", **polja)


class GrobAdminTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = napravi_admina()
        cls.grob, cls.pokojnik, cls.ana = napravi_grob("ADM234", "ana@example.com", naziv="Obitelj Adminić")
        cls.drugi, _, _ = napravi_grob("ADM235", "boris@example.com", naziv="Obitelj Drugić")

    def setUp(self):
        self.client.force_login(self.admin)

    def nadji(self, upit):
        odgovor = self.client.get(POPIS, {"q": upit})
        self.assertEqual(odgovor.status_code, 200)
        return list(odgovor.context["cl"].result_list)

    def test_pretraga_po_kodu_emailu_nazivu_vlasniku_i_oznaci(self):
        for upit in ("ADM234", "adm234", "ana@example.com", "Adminić", "Stjepan", "Polje X"):
            with self.subTest(upit=upit):
                nadjeni = self.nadji(upit)
                self.assertIn(self.grob, nadjeni)
        self.assertEqual(self.nadji("ADM234"), [self.grob])
        self.assertEqual(self.nadji("boris@example.com"), [self.drugi])

    def test_stupci_brojeva_i_datum_aktivacije(self):
        Pokojnik.objects.create(grob=self.grob, ime="Ivo", prezime="Adminić")
        druga = Pokojnik.objects.create(grob=self.grob, ime="Mara", prezime="Adminić")
        slika = {"vrsta": Medij.Vrsta.SLIKA, "status": Medij.Status.GOTOV}
        Medij.objects.create(pokojnik=self.pokojnik, **slika)
        Medij.objects.create(pokojnik=druga, **slika)
        Medij.objects.create(pokojnik=druga, vrsta=Medij.Vrsta.SLIKA, status=Medij.Status.GRESKA)
        video = {"vrsta": Medij.Vrsta.VIDEO, "status": Medij.Status.GOTOV}
        Medij.objects.create(pokojnik=self.pokojnik, trajanje_sekundi=70, **video)
        Medij.objects.create(pokojnik=druga, trajanje_sekundi=20, **video)
        aktivirano = timezone.now()
        self.grob.plocica.aktivirana_u = aktivirano
        self.grob.plocica.save()

        # Pretraga po imenu pokojnika spaja iste tablice: brojevi se ne smiju udvostručiti.
        for upit in ("", "Adminić"):
            with self.subTest(upit=upit):
                odgovor = self.client.get(POPIS, {"q": upit})
                grob = next(g for g in odgovor.context["cl"].result_list if g.pk == self.grob.pk)
                model_admin = odgovor.context["cl"].model_admin
                self.assertEqual(model_admin.broj_pokojnika(grob), 3)
                self.assertEqual(model_admin.broj_slika(grob), 2)  # slika s greškom se ne broji
                self.assertEqual(model_admin.minute_videa(grob), 2)  # 90 s je 2 minute (naviše)
                self.assertEqual(model_admin.datum_aktivacije(grob), aktivirano)
        odgovor = self.client.get(POPIS)
        drugi = next(g for g in odgovor.context["cl"].result_list if g.pk == self.drugi.pk)
        self.assertEqual(model_admin.minute_videa(drugi), 0)

    def test_broj_upita_ne_raste_s_brojem_grobova(self):
        with CaptureQueriesContext(connection) as prije:
            self.assertEqual(self.client.get(POPIS).status_code, 200)
        for i in range(8):
            grob, pokojnik, _ = napravi_grob(f"ADN{i + 2}X{i + 2}", f"k{i}@example.com", naziv=f"Obitelj {i}")
            Medij.objects.create(pokojnik=pokojnik, vrsta=Medij.Vrsta.SLIKA, status=Medij.Status.GOTOV)
        with self.assertNumQueries(len(prije.captured_queries)):
            odgovor = self.client.get(POPIS)
        self.assertEqual(len(odgovor.context["cl"].result_list), 10)
        self.assertLessEqual(len(prije.captured_queries), 10)

    def test_link_otvori_vlasnicki_dio_samo_za_superusera(self):
        self.assertContains(self.client.get(POPIS), 'href="/vlasnik/ADM234/"')
        osoblje = Korisnik.objects.create(username="osoblje", email="osoblje@example.com", is_staff=True)
        osoblje.user_permissions.set(Permission.objects.filter(codename="view_grob"))
        self.client.force_login(osoblje)
        odgovor = self.client.get(POPIS)
        self.assertEqual(odgovor.status_code, 200)
        self.assertNotContains(odgovor, 'href="/vlasnik/ADM234/"')

    def test_lozinka_hash_nije_u_adminu(self):
        odgovor = self.client.get(f"{POPIS}{self.grob.pk}/change/")
        self.assertEqual(odgovor.status_code, 200)
        self.assertNotContains(odgovor, "lozinka_hash")
        self.assertNotContains(odgovor, self.grob.lozinka_hash)
        self.assertContains(odgovor, "Otvori vlasnički dio")


class PromjenaKontaktaTest(TestCase):
    """Odluka 19: kontakt za prijavu mijenja se samo uz razlog i potvrdu."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = napravi_admina()
        cls.grob, _, cls.ana = napravi_grob("ADM236", "ana@example.com")
        cls.grob.pokojnici.all().delete()  # forma bez redaka pokojnika
        cls.novi = Korisnik.objects.create(username="novi@example.com", email="novi@example.com")

    def setUp(self):
        self.client.force_login(self.admin)

    def spremi(self, **promjene):
        podaci = {
            "plocica": self.grob.plocica_id,
            "partner": self.grob.partner_id,
            "naziv": self.grob.naziv,
            "oznaka_grobnog_mjesta": self.grob.oznaka_grobnog_mjesta,
            "vlasnik_ime": self.grob.vlasnik_ime,
            "kontakt_za_prijavu": self.ana.pk,
            "napomena": "Stara napomena.",
            "razlog_promjene_kontakta": "",
            "pokojnici-TOTAL_FORMS": 0,
            "pokojnici-INITIAL_FORMS": 0,
            "obiteljski_linkovi-TOTAL_FORMS": 0,
            "obiteljski_linkovi-INITIAL_FORMS": 0,
            **promjene,
        }
        return self.client.post(f"{POPIS}{self.grob.pk}/change/", podaci)

    def test_bez_razloga_promjena_se_ne_sprema(self):
        for razlog in ("", "   "):
            with self.subTest(razlog=razlog):
                odgovor = self.spremi(kontakt_za_prijavu=self.novi.pk, razlog_promjene_kontakta=razlog)
                self.assertEqual(odgovor.status_code, 200)
                self.assertIn("razlog_promjene_kontakta", odgovor.context["adminform"].form.errors)
                self.grob.refresh_from_db()
                self.assertEqual(self.grob.kontakt_za_prijavu, self.ana)

    def test_s_razlogom_sprema_se_i_zapisuje_u_napomenu(self):
        odgovor = self.spremi(
            kontakt_za_prijavu=self.novi.pk,
            razlog_promjene_kontakta="Potvrda uprave, e-mail od 3. 2.",
        )
        self.assertRedirects(odgovor, POPIS)
        self.grob.refresh_from_db()
        self.assertEqual(self.grob.kontakt_za_prijavu, self.novi)
        self.assertTrue(self.grob.napomena.startswith("Stara napomena.\n"))
        self.assertIn("ana@example.com → novi@example.com", self.grob.napomena)
        self.assertIn("Potvrda uprave, e-mail od 3. 2.", self.grob.napomena)
        self.assertIn("admin", self.grob.napomena)

    def test_bez_promjene_kontakta_razlog_ne_treba(self):
        self.assertRedirects(self.spremi(naziv="Obitelj Nović"), POPIS)
        self.grob.refresh_from_db()
        self.assertEqual(self.grob.naziv, "Obitelj Nović")
        self.assertEqual(self.grob.napomena, "Stara napomena.")

    def test_administrator_ne_moze_biti_kontakt(self):
        odgovor = self.spremi(kontakt_za_prijavu=self.admin.pk, razlog_promjene_kontakta="Probni razlog")
        self.assertEqual(odgovor.status_code, 200)
        self.assertIn("kontakt_za_prijavu", odgovor.context["adminform"].form.errors)


class PlocicaAdminTest(TestCase):
    def test_filtri_po_partneru_seriji_i_statusu(self):
        grob, _, _ = napravi_grob("ADM237", "ana@example.com")
        self.client.force_login(napravi_admina())
        serija = grob.plocica.serija
        for upit in (
            {"status__exact": "aktivirana"},
            {"serija__partner__id__exact": serija.partner_id},
            {"serija__id__exact": serija.pk},
        ):
            with self.subTest(upit=upit):
                odgovor = self.client.get("/admin/jezgra/plocica/", upit)
                self.assertEqual(odgovor.status_code, 200)
                self.assertEqual(list(odgovor.context["cl"].result_list), [grob.plocica])
        odgovor = self.client.get("/admin/jezgra/plocica/", {"status__exact": "neaktivirana"})
        self.assertEqual(list(odgovor.context["cl"].result_list), [])


class PonovnaObradaTest(PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(napravi_admina())
        _, self.pokojnik, _ = napravi_grob("ADM238", "ana@example.com")

    def medij(self, status=Medij.Status.GRESKA, s_izvornikom=True):
        kljuc = f"ulaz/{self.pokojnik.grob_id}/{status}{Medij.objects.count()}"
        if s_izvornikom:
            default_storage.save(kljuc, ContentFile((DATOTEKE / "gps.jpg").read_bytes()))
        return Medij.objects.create(
            pokojnik=self.pokojnik,
            vrsta=Medij.Vrsta.SLIKA,
            status=status,
            kljuc_izvornika=kljuc,
            poruka_greske="Obrada nije uspjela.",
        )

    def akcija(self, *mediji):
        return self.client.post(
            "/admin/mediji/medij/",
            {"action": "ponovno_obradi", "_selected_action": [m.pk for m in mediji]},
            follow=True,
        )

    def test_filtar_po_statusu(self):
        greska, gotov = self.medij(), self.medij(status=Medij.Status.GOTOV, s_izvornikom=False)
        odgovor = self.client.get("/admin/mediji/medij/", {"status__exact": "greska"})
        self.assertEqual(list(odgovor.context["cl"].result_list), [greska])
        self.assertNotIn(gotov, odgovor.context["cl"].result_list)

    def test_medij_s_greskom_ponovno_se_obradjuje_u_pozadini(self):
        medij = self.medij()
        with self.captureOnCommitCallbacks(execute=True):
            odgovor = self.akcija(medij)
        self.assertContains(odgovor, "Ponovna obrada pokrenuta za 1 medija.")
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GOTOV)  # u testovima zadatak radi odmah
        self.assertEqual(medij.poruka_greske, "")
        self.assertTrue(medij.datoteka.name.startswith(f"grobovi/{self.pokojnik.grob_id}/"))

    def test_zadatak_se_salje_redu_tek_nakon_commita(self):
        medij = self.medij()
        with mock.patch("mediji.admin.async_task") as zadatak:
            with self.captureOnCommitCallbacks(execute=True):
                self.akcija(medij)
        zadatak.assert_called_once_with("mediji.zadaci.obradi", medij.pk)

    def test_bez_izvornika_i_bez_greske_ne_pokrece_se(self):
        bez = self.medij(s_izvornikom=False)
        gotov = self.medij(status=Medij.Status.GOTOV)
        with mock.patch("mediji.admin.async_task") as zadatak:
            with self.captureOnCommitCallbacks(execute=True):
                odgovor = self.akcija(bez, gotov)
        zadatak.assert_not_called()
        self.assertContains(odgovor, "Izvornik više ne postoji za 1 medija.")
        self.assertContains(odgovor, "Preskočeno je 1 medija")
        bez.refresh_from_db()
        gotov.refresh_from_db()
        self.assertEqual(bez.status, Medij.Status.GRESKA)
        self.assertEqual(gotov.status, Medij.Status.GOTOV)


class UlazAdministratoraTest(PrivremeniMediji, TestCase):
    """Usluga „pošaljite nam slike, mi postavimo”: superuser radi u tuđem grobu."""

    def setUp(self):
        super().setUp()
        self.admin = napravi_admina()
        self.grob, self.pokojnik, self.ana = napravi_grob("ADM239", "ana@example.com")

    def test_superuser_dodaje_sliku_u_tudji_grob_i_to_je_zabiljezeno(self):
        self.client.force_login(self.admin)
        sadrzaj = (DATOTEKE / "gps.jpg").read_bytes()
        with self.assertLogs("vlasnik.dozvole", "WARNING") as zapisi:
            odgovor = self.client.post(
                "/vlasnik/ADM239/mediji/priprema/",
                json.dumps(
                    {"pokojnik_id": self.pokojnik.pk, "naziv": "a.jpg", "vrsta": "image/jpeg", "velicina": len(sadrzaj)}
                ),
                content_type="application/json",
            )
            self.assertEqual(odgovor.status_code, 200)
            medij = Medij.objects.get(pk=odgovor.json()["id"])
            default_storage.save(medij.kljuc_izvornika, ContentFile(sadrzaj))
            with self.captureOnCommitCallbacks(execute=True):
                odgovor = self.client.post(f"/vlasnik/ADM239/mediji/{medij.pk}/poslano/")
            self.assertEqual(odgovor.status_code, 200)
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GOTOV)
        self.assertEqual(medij.pokojnik, self.pokojnik)
        self.assertEqual(len(zapisi.records), 2)  # priprema i potvrda
        poruka = zapisi.records[0].getMessage()
        self.assertIn("admin", poruka)  # tko
        self.assertIn("ADM239", poruka)  # koji grob
        self.assertIn(f"id {self.grob.pk}", poruka)
        self.assertRegex(poruka, r"u \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")  # kada

    def test_vlasnik_u_svom_grobu_ne_ostavlja_zapis(self):
        self.client.force_login(self.ana)
        with self.assertNoLogs("vlasnik.dozvole", "WARNING"):
            self.assertEqual(self.client.get("/vlasnik/ADM239/").status_code, 200)

    def test_dozvole_se_ne_mijenjaju(self):
        osoblje = Korisnik.objects.create(username="osoblje", email="osoblje@example.com", is_staff=True)
        self.client.force_login(osoblje)
        with self.assertNoLogs("vlasnik.dozvole", "WARNING"):
            self.assertEqual(self.client.get("/vlasnik/ADM239/").status_code, 404)
