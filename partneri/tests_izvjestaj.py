"""Mjesečni izvještaj o aktivacijama po partneru (P-37)."""

import csv
import io
from datetime import datetime
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.utils import timezone

from jezgra.models import Grob, Partner, Plocica, Pokojnik, SerijaPlocica
from korisnici.models import Korisnik
from partneri.izvjestaji import (
    aktivacije_po_mjesecima,
    granice_mjeseca,
    mjesecni_izvjestaj,
)

ZAGREB = ZoneInfo("Europe/Zagreb")
UTC = ZoneInfo("UTC")


def zagreb(*dijelovi):
    return datetime(*dijelovi, tzinfo=ZAGREB)


class Tvornica:
    """Mali pomoćnik za partnere, serije i aktivirane pločice s grobom."""

    brojac = 0

    @classmethod
    def partner(cls, naziv, postotak="25.00"):
        return Partner.objects.create(naziv=naziv, postotak_provizije=Decimal(postotak))

    @classmethod
    def serija(cls, partner, cijena="119.00"):
        cls.brojac += 1
        return SerijaPlocica.objects.create(
            partner=partner, oznaka=f"S-{cls.brojac}", broj_komada=10, maloprodajna_cijena=Decimal(cijena)
        )

    @classmethod
    def plocica(cls, serija, kod=None, aktivirana_u=None, partner_groba=None, naziv="Obitelj Probić"):
        cls.brojac += 1
        kod = kod or f"T{cls.brojac:05d}"[:6]
        plocica = Plocica.objects.create(
            serija=serija,
            kod=kod,
            aktivacijski_kod_hash="!",
            status=Plocica.Status.AKTIVIRANA if aktivirana_u else Plocica.Status.NEAKTIVIRANA,
            aktivirana_u=aktivirana_u,
        )
        if aktivirana_u:
            kontakt, _ = Korisnik.objects.get_or_create(
                username="kontakt", defaults={"email": "kontakt@example.com"}
            )
            Grob.objects.create(
                plocica=plocica,
                partner=partner_groba or serija.partner,
                naziv=naziv,
                oznaka_grobnog_mjesta=f"Polje A, br. {cls.brojac}",
                vlasnik_ime="Stjepan Probić",
                kontakt_za_prijavu=kontakt,
                lozinka_hash="!",
            )
        return plocica


class IzvjestajTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.demo = Tvornica.partner("Demo groblje")
        redovna = Tvornica.serija(cls.demo)
        pilot = Tvornica.serija(cls.demo, cijena="49.00")
        cls.u_sijecnju = [
            Tvornica.plocica(redovna, aktivirana_u=zagreb(2027, 1, 3, 10, 0)),
            Tvornica.plocica(redovna, aktivirana_u=zagreb(2027, 1, 15, 12, 0)),
            # 31. siječnja u 23:30 po zagrebačkom vremenu (u UTC-u 22:30 istog dana)
            Tvornica.plocica(pilot, aktivirana_u=zagreb(2027, 1, 31, 23, 30)),
        ]
        # 1. veljače u 00:30 po našem vremenu, a u UTC-u još 31. siječnja: veljača.
        Tvornica.plocica(redovna, aktivirana_u=datetime(2027, 1, 31, 23, 30, tzinfo=UTC))
        Tvornica.plocica(redovna)  # na zalihi
        drugi = Tvornica.partner("Drugo groblje")
        Tvornica.plocica(Tvornica.serija(drugi), aktivirana_u=zagreb(2027, 1, 10, 9, 0))

    def test_tri_aktivacije_iznos_i_udio_na_cent(self):
        izvjestaj = mjesecni_izvjestaj(self.demo, 2027, 1)
        self.assertEqual(izvjestaj.broj, 3)
        self.assertEqual(izvjestaj.aktivirane, self.u_sijecnju)
        self.assertEqual(izvjestaj.ukupno, Decimal("287.00"))
        self.assertEqual(izvjestaj.udio_partnera, Decimal("71.75"))
        self.assertEqual(izvjestaj.nama, Decimal("215.25"))
        for iznos in (izvjestaj.ukupno, izvjestaj.udio_partnera, izvjestaj.nama):
            self.assertIsInstance(iznos, Decimal)

    def test_zaokruzivanje_na_cent(self):
        self.demo.postotak_provizije = Decimal("33.33")
        izvjestaj = mjesecni_izvjestaj(self.demo, 2027, 1)
        self.assertEqual(izvjestaj.udio_partnera, Decimal("95.66"))  # 287 × 33,33 % = 95,6571
        self.assertEqual(izvjestaj.nama, Decimal("191.34"))
        self.assertEqual(izvjestaj.udio_partnera + izvjestaj.nama, izvjestaj.ukupno)

    def test_granice_mjeseca_po_zagrebackom_vremenu(self):
        self.assertIn(self.u_sijecnju[2], mjesecni_izvjestaj(self.demo, 2027, 1).aktivirane)
        veljaca = mjesecni_izvjestaj(self.demo, 2027, 2)
        self.assertEqual(veljaca.broj, 1)
        self.assertEqual(granice_mjeseca(2027, 12), (zagreb(2027, 12, 1), zagreb(2028, 1, 1)))
        # Ljetno vrijeme: 31. srpnja u 23:30 kod nas je 21:30 UTC.
        Tvornica.plocica(Tvornica.serija(self.demo), aktivirana_u=zagreb(2027, 7, 31, 23, 30))
        self.assertEqual(mjesecni_izvjestaj(self.demo, 2027, 7).broj, 1)
        self.assertEqual(mjesecni_izvjestaj(self.demo, 2027, 8).broj, 0)

    def test_prazan_mjesec(self):
        izvjestaj = mjesecni_izvjestaj(self.demo, 2026, 5)
        self.assertEqual((izvjestaj.broj, izvjestaj.ukupno, izvjestaj.udio_partnera), (0, Decimal("0"), Decimal("0")))

    def test_partner_se_racuna_s_groba(self):
        """Pločica iz serije drugog partnera, a grob je prodao demo partner (ispravljena serija)."""
        drugi = Partner.objects.get(naziv="Drugo groblje")
        Tvornica.plocica(Tvornica.serija(drugi), aktivirana_u=zagreb(2027, 1, 20, 9, 0), partner_groba=self.demo)
        self.assertEqual(mjesecni_izvjestaj(self.demo, 2027, 1).broj, 4)
        self.assertEqual(mjesecni_izvjestaj(drugi, 2027, 1).broj, 1)

    def test_dodatni_pokojnici(self):
        grob = self.u_sijecnju[0].grob
        drugi_grob = self.u_sijecnju[1].grob
        with mock.patch("django.utils.timezone.now", return_value=zagreb(2027, 1, 3, 10, 5)):
            Pokojnik.objects.create(grob=grob, ime="Prvi", prezime="P")
            Pokojnik.objects.create(grob=drugi_grob, ime="Prvi", prezime="D")
        with mock.patch("django.utils.timezone.now", return_value=zagreb(2027, 3, 2, 10, 0)):
            Pokojnik.objects.create(grob=grob, ime="Drugi", prezime="P")
            Pokojnik.objects.create(grob=grob, ime="Treći", prezime="P")
            Pokojnik.objects.create(grob=self.u_sijecnju[2].grob, ime="Prvi u svom grobu", prezime="X")
        self.assertEqual(mjesecni_izvjestaj(self.demo, 2027, 1).dodatni_pokojnici, 0)
        self.assertEqual(mjesecni_izvjestaj(self.demo, 2027, 3).dodatni_pokojnici, 2)

    def test_aktivacije_po_mjesecima(self):
        with mock.patch("partneri.izvjestaji.timezone.now", return_value=zagreb(2027, 2, 10, 12, 0)):
            mjeseci = aktivacije_po_mjesecima(self.demo)
        self.assertEqual(len(mjeseci), 12)
        self.assertEqual((mjeseci[0]["godina"], mjeseci[0]["mjesec"], mjeseci[0]["broj"]), (2027, 2, 1))
        self.assertEqual((mjeseci[1]["mjesec"], mjeseci[1]["broj"]), (1, 3))
        self.assertEqual((mjeseci[11]["godina"], mjeseci[11]["mjesec"], mjeseci[11]["broj"]), (2026, 3, 0))


class AdminIzvjestajTest(TestCase):
    adresa = "/admin/partneri/mjesecniizvjestaj/"

    @classmethod
    def setUpTestData(cls):
        cls.demo = Tvornica.partner("Demo groblje")
        serija = Tvornica.serija(cls.demo)
        Tvornica.plocica(serija, kod="K7M4QX", aktivirana_u=zagreb(2027, 1, 3, 10, 0), naziv="Obitelj Šimić-Đurić")
        Tvornica.plocica(serija, kod="AB2CD3", aktivirana_u=zagreb(2027, 1, 4, 10, 0), naziv="=HYPERLINK(\"x\")")
        cls.osoblje = Korisnik.objects.create(username="osoblje", email="osoblje@example.com", is_staff=True)

    def upit(self, **dodatno):
        return {"partner": self.demo.pk, "godina": 2027, "mjesec": 1, **dodatno}

    def test_osoblje_vidi_izvjestaj(self):
        self.client.force_login(self.osoblje)
        self.assertContains(self.client.get("/admin/"), self.adresa)
        odgovor = self.client.get(self.adresa, self.upit())
        self.assertEqual(odgovor.status_code, 200)
        self.assertEqual(odgovor.context["izvjestaj"].broj, 2)
        self.assertContains(odgovor, "Obitelj Šimić-Đurić")
        self.assertContains(odgovor, "238,00")
        self.assertContains(odgovor, "59,50")

    def test_bez_is_staff_nema_izvjestaja(self):
        obicni = Korisnik.objects.create(username="obicni", email="obicni@example.com")
        partner = Korisnik.objects.create(username="p", email="p@example.com", partner=self.demo)
        for korisnik in (None, obicni, partner):
            with self.subTest(korisnik=korisnik):
                self.client.logout()
                if korisnik:
                    self.client.force_login(korisnik)
                for upit in (self.upit(), self.upit(csv="1")):
                    odgovor = self.client.get(self.adresa, upit)
                    self.assertEqual(odgovor.status_code, 302)
                    self.assertIn("/admin/login/", odgovor["Location"])

    def test_csv_utf8_s_bom_om_i_bez_formula(self):
        self.client.force_login(self.osoblje)
        odgovor = self.client.get(self.adresa, self.upit(csv="1"))
        self.assertEqual(odgovor["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn('attachment; filename="izvjestaj-', odgovor["Content-Disposition"])
        self.assertTrue(odgovor.content.startswith(b"\xef\xbb\xbf"))
        redovi = list(csv.reader(io.StringIO(odgovor.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(
            redovi[0],
            ["Kod pločice", "Serija", "Datum aktivacije", "Naziv groba", "Oznaka grobnog mjesta", "Maloprodajna cijena (€)"],
        )
        self.assertEqual(redovi[1][0], "K7M4QX")
        self.assertEqual(redovi[1][2], "03.01.2027. 10:00")
        self.assertEqual(redovi[1][3], "Obitelj Šimić-Đurić")
        self.assertEqual(redovi[1][5], "119,00")
        self.assertEqual(redovi[2][3], "'=HYPERLINK(\"x\")")
        self.assertIn(["Udio partnera (€)", "59,50"], redovi)

    def test_neispravan_upit_ne_rusi_stranicu(self):
        self.client.force_login(self.osoblje)
        for upit in ({"partner": 999999, "godina": 2027, "mjesec": 1}, self.upit(mjesec=13), self.upit(godina="x")):
            with self.subTest(upit=upit):
                odgovor = self.client.get(self.adresa, upit)
                self.assertEqual(odgovor.status_code, 200)
                self.assertIsNone(odgovor.context["izvjestaj"])

    def test_vremenska_zona_aplikacije(self):
        self.assertEqual(str(timezone.get_default_timezone()), "Europe/Zagreb")
