"""Broj upita na glavnim stranicama ne raste s brojem podataka (Kvaliteta, N+1).

Svaka stranica se otvori s malo podataka, zatim se doda još istih (pokojnika,
srodnika, medija, poruka, zahtjeva, grobova, aktivacija) i broj upita mora
ostati isti. Profil i popis grobova u adminu već imaju takve testove
(pristup/tests.py, pristup/tests_profilna.py, knjiga/tests_knjiga.py, jezgra/tests_admin.py).
"""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from jezgra.models import Plocica, Pokojnik, Srodnik
from knjiga.models import PorukaSjecanja
from korisnici.models import Korisnik
from mediji.models import Medij
from mediji.tests.pomocno import napravi_grob
from pristup.models import ZahtjevZaPristup


class StalanBrojUpitaMixin:
    def broj_upita(self, adresa, **kwargs):
        with CaptureQueriesContext(connection) as upiti:
            odgovor = self.client.get(adresa, **kwargs)
        self.assertEqual(odgovor.status_code, 200, adresa)
        return len(upiti.captured_queries)

    def provjeri_stalno(self, adresa, dodaj, **kwargs):
        """Broj upita prije i nakon što dodaj() doda još podataka mora biti isti."""
        self.client.get(adresa, **kwargs)  # zagrijavanje (npr. ContentType u predmemoriji)
        prije = self.broj_upita(adresa, **kwargs)
        dodaj()
        with self.assertNumQueries(prije):
            self.client.get(adresa, **kwargs)
        return prije


class VlasnikUpitiTest(StalanBrojUpitaMixin, TestCase):
    def setUp(self):
        self.grob, self.pokojnik, self.ana = napravi_grob("UPT234", "ana@example.com")
        self.client.force_login(self.ana)
        self.broj = 0

    def novi_pokojnik(self, grob=None):
        self.broj += 1
        return Pokojnik.objects.create(grob=grob or self.grob, ime=f"Ime{self.broj}", prezime="Upitić", redoslijed=self.broj)

    def test_popis_grobova(self):
        def dodaj():
            for i in range(4):
                grob, pokojnik, _ = napravi_grob(f"UPV{i}2{i}", "ana@example.com", naziv=f"Obitelj {i}")
                PorukaSjecanja.objects.create(pokojnik=pokojnik, ime_autora="A", tekst="x")
                ZahtjevZaPristup.objects.create(grob=grob, ime="Z", email="z@example.com")

        self.provjeri_stalno("/vlasnik/", dodaj)

    def test_grob(self):
        self.provjeri_stalno("/vlasnik/UPT234/", lambda: [self.novi_pokojnik() for _ in range(5)])

    def test_pokojnik_sa_srodnicima(self):
        drugi_grob, _, _ = napravi_grob("UPT235", "ana@example.com", naziv="Drugi grob")

        def dodaj():
            for _ in range(3):
                Srodnik.objects.create(pokojnik=self.pokojnik, vrsta_srodstva="brat", povezani_pokojnik=self.novi_pokojnik())
                Srodnik.objects.create(pokojnik=self.pokojnik, vrsta_srodstva="sin", ime_i_prezime="Živi Upitić")
                self.novi_pokojnik(drugi_grob)  # izbornik povezanog pokojnika grupira po grobovima

        self.provjeri_stalno(f"/vlasnik/UPT234/pokojnik/{self.pokojnik.pk}/", dodaj)

    def test_mediji(self):
        def dodaj():
            for i in range(4):
                Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="u_obradi", redoslijed=10 + i)
                Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="greska", poruka_greske="x")
                Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="gotov", skriven=True)

        Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="gotov")
        adresa = f"/vlasnik/UPT234/pokojnik/{self.pokojnik.pk}/mediji/"
        self.provjeri_stalno(adresa, dodaj)
        self.provjeri_stalno(adresa, dodaj, headers={"HX-Request": "true"})

    def test_knjiga(self):
        drugi = self.novi_pokojnik()

        def dodaj():
            for p in (self.pokojnik, drugi):
                PorukaSjecanja.objects.create(pokojnik=p, ime_autora="A", tekst="x")
                PorukaSjecanja.objects.create(pokojnik=p, ime_autora="B", tekst="y", status="odobrena")

        self.provjeri_stalno("/vlasnik/UPT234/knjiga/", dodaj)

    def test_zahtjevi(self):
        def dodaj():
            for i in range(3):
                ZahtjevZaPristup.objects.create(grob=self.grob, ime=f"Z{i}", email="z@example.com")
                ZahtjevZaPristup.objects.create(grob=self.grob, ime=f"R{i}", email="r@example.com", status="odbijen")

        self.provjeri_stalno("/vlasnik/UPT234/zahtjevi/", dodaj)


class JavniUpitiTest(StalanBrojUpitaMixin, TestCase):
    def setUp(self):
        self.grob, self.pokojnik, _ = napravi_grob("JVU234", "ana@example.com")
        Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Upitić", redoslijed=2)
        self.client.post("/g/JVU234/", {"lozinka": "lozinka-groba"})

    def test_grob_s_profilnim_slikama(self):
        def s_profilnom(i):
            pokojnik = Pokojnik.objects.create(grob=self.grob, ime=f"P{i}", prezime="Upitić", redoslijed=10 + i)
            slika = Medij.objects.create(pokojnik=pokojnik, vrsta="slika", status="gotov", slicica="s.webp")
            pokojnik.profilna_slika = slika
            pokojnik.save()

        s_profilnom(0)  # upit za profilne postoji samo kad netko ima profilnu
        self.provjeri_stalno("/g/JVU234/", lambda: [s_profilnom(i) for i in range(1, 5)])

    def test_profil_sa_srodnicima_medijima_i_porukama(self):
        def dodaj():
            for i in range(3):
                povezani = Pokojnik.objects.create(grob=self.grob, ime=f"S{i}", prezime="Upitić", redoslijed=20 + i)
                Srodnik.objects.create(pokojnik=self.pokojnik, vrsta_srodstva="brat", povezani_pokojnik=povezani)
                Srodnik.objects.create(pokojnik=self.pokojnik, vrsta_srodstva="sin", ime_i_prezime="Ž", pristanak_na_prikaz=True)
                Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="gotov", slicica="s.webp", datoteka="d.webp")
                Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="gotov", slicica="s.webp", datoteka="v.mp4")
                PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora="A", tekst="x", status="odobrena")

        self.provjeri_stalno(f"/g/JVU234/{self.pokojnik.pk}/", dodaj)


class PartnerUpitiTest(StalanBrojUpitaMixin, TestCase):
    def setUp(self):
        self.grob, _, _ = napravi_grob("PTU234", "ana@example.com")
        self.aktiviraj(self.grob.plocica)
        korisnik = Korisnik.objects.create(username="uprava@example.com", email="uprava@example.com", partner=self.grob.partner)
        self.client.force_login(korisnik)
        self.sada = timezone.localtime()

    def aktiviraj(self, plocica):
        Plocica.objects.filter(pk=plocica.pk).update(aktivirana_u=timezone.now())

    def dodaj_aktivacije(self):
        for i in range(4):
            grob, _, _ = napravi_grob(f"PTV{i}2{i}", f"k{i}@example.com", naziv=f"Obitelj {i}")
            self.aktiviraj(grob.plocica)
        Plocica.objects.create(serija=self.grob.plocica.serija, kod="PTZ999", aktivacijski_kod_hash="!")

    def test_pregled(self):
        self.provjeri_stalno("/partner/", self.dodaj_aktivacije)

    def test_izvjestaj(self):
        self.provjeri_stalno(f"/partner/izvjestaj/{self.sada.year}/{self.sada.month}/", self.dodaj_aktivacije)


class AdminUpitiTest(StalanBrojUpitaMixin, TestCase):
    """Popisi u administraciji (popis grobova ima i jezgra/tests_admin.py)."""

    def setUp(self):
        self.admin = Korisnik.objects.create_superuser("admin-upiti", "admin-upiti@example.com", "x")
        self.client.force_login(self.admin)
        self.i = 0
        self.dodaj()

    def dodaj(self):
        for _ in range(3):
            self.i += 1
            grob, pokojnik, kontakt = napravi_grob(f"ADU{self.i:03d}", f"k{self.i}@example.com", naziv=f"Obitelj {self.i}")
            kontakt.partner = grob.partner
            kontakt.save()
            povezani = Pokojnik.objects.create(grob=grob, ime="Brat", prezime=f"B{self.i}")
            Srodnik.objects.create(pokojnik=pokojnik, vrsta_srodstva="brat", povezani_pokojnik=povezani)
            Srodnik.objects.create(pokojnik=pokojnik, vrsta_srodstva="sin", ime_i_prezime="Živi")
            medij = Medij.objects.create(pokojnik=pokojnik, vrsta="slika", status="gotov")
            poruka = PorukaSjecanja.objects.create(pokojnik=pokojnik, ime_autora="A", tekst="x")
            ZahtjevZaPristup.objects.create(grob=grob, ime="Z", email="z@example.com")
            grob.obiteljski_linkovi.create()
            from knjiga.models import PrijavaSadrzaja

            PrijavaSadrzaja.objects.create(pokojnik=pokojnik, medij=medij, razlog="drugo")
            PrijavaSadrzaja.objects.create(pokojnik=pokojnik, poruka=poruka, razlog="drugo")

    def test_popisi(self):
        for adresa in (
            "/admin/jezgra/grob/",
            "/admin/jezgra/plocica/",
            "/admin/jezgra/serijaplocica/",
            "/admin/jezgra/pokojnik/",
            "/admin/jezgra/srodnik/",
            "/admin/mediji/medij/",
            "/admin/knjiga/porukasjecanja/",
            "/admin/knjiga/prijavasadrzaja/",
            "/admin/pristup/zahtjevzapristup/",
            "/admin/pristup/obiteljskilink/",
            "/admin/korisnici/korisnik/",
        ):
            with self.subTest(adresa=adresa):
                self.provjeri_stalno(adresa, self.dodaj)
