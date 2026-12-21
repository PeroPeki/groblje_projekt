"""Testovi aktivacije i dozvola od početka do kraja (P-25).

Pojedinačni slučajevi su u aktivacija/tests.py, pristup/tests*.py i vlasnik/tests*.py.
Ovdje su cijeli put obitelji i dodatne provjere dozvola za sve vlasničke URL-ove.
"""

import re

from django.core import mail
from django.test import TestCase

from aktivacija.tests import AKT_KOD, PODACI_GROBA, napravi_plocicu, napravi_seriju
from jezgra.models import Grob, Plocica
from korisnici.models import Korisnik

from . import tests as vlasnik_testovi
from .tests import VlasnickiDioBaza, link_iz_poruke


class CijeliPutObiteljiTest(TestCase):
    """Aktivacija → prijava linkom → uređivanje → obiteljski link → zahtjev → poništavanje."""

    def test_od_aktivacije_do_ponistenog_obiteljskog_linka(self):
        napravi_plocicu(napravi_seriju(), "K7M4QX")
        vlasnica = self.client

        # 1. Aktivacija: kod, podaci groba, prvi pokojnik.
        vlasnica.post("/aktivacija/K7M4QX/", {"aktivacijski_kod": AKT_KOD})
        vlasnica.post("/aktivacija/K7M4QX/grob/", PODACI_GROBA)
        vlasnica.post("/aktivacija/K7M4QX/pokojnik/", {"ime": "Marija", "prezime": "Probić"})
        grob = Grob.objects.get(plocica__kod="K7M4QX")
        self.assertEqual(grob.plocica.status, Plocica.Status.AKTIVIRANA)
        self.assertEqual(grob.partner.naziv, "Gradsko groblje Primjerovo")
        self.assertEqual(len(mail.outbox), 1)  # dobrodošlica

        # 2. Odjava i ponovna prijava linkom iz e-maila.
        vlasnica.post("/vlasnik/odjava/")
        vlasnica.post("/vlasnik/prijava/", {"email": "unuka@example.com"})
        token = link_iz_poruke(mail.outbox[-1]).split("sesame=")[1]
        self.assertRedirects(vlasnica.post("/vlasnik/potvrda/", {"sesame": token}), "/vlasnik/")

        # 3. Drugi pokojnik i srodnik.
        vlasnica.post("/vlasnik/K7M4QX/pokojnik/novi/", {"ime": "Josip", "prezime": "Probić"})
        marija, josip = grob.pokojnici.all()
        vlasnica.post(
            f"/vlasnik/K7M4QX/pokojnik/{marija.pk}/srodnik/novi/",
            {"vrsta_srodstva": "suprug", "vrsta_osobe": "pokojnik", "povezani_pokojnik": josip.pk},
        )

        # 4. Posjetitelj bez lozinke traži pristup, vlasnica ga odobrava.
        posjetitelj = self.client_class()
        self.assertTemplateUsed(posjetitelj.get("/g/K7M4QX/"), "javno/zakljucano.html")
        posjetitelj.post(
            "/g/K7M4QX/zahtjev/", {"ime": "Petra", "email": "petra@example.com", "poruka": "Unuka sam."}
        )
        self.assertEqual(mail.outbox[-1].to, ["unuka@example.com"])
        zahtjev = grob.zahtjevi_za_pristup.get()
        vlasnica.post(f"/vlasnik/K7M4QX/zahtjevi/{zahtjev.pk}/odobri/")
        self.assertEqual(mail.outbox[-1].to, ["petra@example.com"])
        link = re.search(r"http://testserver(/g/K7M4QX/o/\S+/)", mail.outbox[-1].body).group(1)

        # 5. Obiteljski link otvara popis s oba pokojnika i obitelj na profilu.
        stranica = posjetitelj.get(link, follow=True)
        self.assertContains(stranica, "Marija Probić")
        self.assertContains(stranica, "Josip Probić")
        self.assertContains(posjetitelj.get(f"/g/K7M4QX/{marija.pk}/"), f'href="/g/K7M4QX/{josip.pk}/"')

        # 6. Poništavanje: posjetitelj ponovno vidi zaključani ekran.
        vlasnica.post("/vlasnik/K7M4QX/postavke/obiteljski-link/ponisti/")
        self.assertTemplateUsed(posjetitelj.get("/g/K7M4QX/"), "javno/zakljucano.html")
        self.assertContains(posjetitelj.get(link), "Ovaj link više ne vrijedi.")


class DozvoleSvihUrlovaTest(VlasnickiDioBaza):
    """Dodatne provjere nad istim popisom URL-ova kao DozvoleTest."""

    def urlovi(self, kod):
        # Isti popis kao u DozvoleTest (klasa se ne uvozi izravno, da se njezini testovi ne ponove).
        return vlasnik_testovi.DozvoleTest.vlasnicki_urlovi(self, kod)

    def test_administrator_bez_superusera_ne_ulazi_u_tudji_grob(self):
        # Osoblje (is_staff) koje nije superuser nema uslugu postavljanja sadržaja.
        self.client.force_login(Korisnik.objects.create(username="osoblje", email="o@example.com", is_staff=True))
        for metoda, adresa, podaci in self.urlovi("AB2CD3"):
            with self.subTest(adresa=adresa, metoda=metoda):
                self.assertEqual(getattr(self.client, metoda)(adresa, podaci).status_code, 404)

    def test_htmx_bez_prijave_na_svakom_urlu_otvara_prijavu(self):
        self.client.logout()
        for metoda, adresa, podaci in self.urlovi("K7M4QX"):
            with self.subTest(adresa=adresa, metoda=metoda):
                odgovor = getattr(self.client, metoda)(adresa, podaci, HTTP_HX_REQUEST="true")
                self.assertEqual(odgovor.status_code, 204)
                self.assertEqual(odgovor["HX-Redirect"], "/vlasnik/prijava/")

    def test_drugi_korisnik_s_htmx_om_takodjer_dobiva_404(self):
        for metoda, adresa, podaci in self.urlovi("AB2CD3"):
            with self.subTest(adresa=adresa, metoda=metoda):
                odgovor = getattr(self.client, metoda)(adresa, podaci, HTTP_HX_REQUEST="true")
                self.assertEqual(odgovor.status_code, 404)

    def test_vlasnicke_stranice_se_ne_predmemoriraju(self):
        for metoda, adresa, podaci in self.urlovi("K7M4QX"):
            if metoda == "get":
                with self.subTest(adresa=adresa):
                    odgovor = self.client.get(adresa)
                    self.assertIn(odgovor.status_code, (200, 404))
                    self.assertIn("no-store", odgovor["Cache-Control"])


class EmailUTestovimaTest(TestCase):
    def test_testovi_ne_salju_stvarne_e_mailove(self):
        from django.core.mail import get_connection

        self.assertEqual(type(get_connection()).__module__, "django.core.mail.backends.locmem")
