"""Sigurnosni pregled, S-5: link za prijavu šalje pozadinski zadatak.

Postojeća i nepostojeća adresa moraju dati isti odgovor, s istim upitima u bazi,
a token za prijavu ne smije završiti u tablicama reda zadataka.
"""

from unittest import mock

from django.core import mail
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django_q.models import OrmQ, Task

from korisnici.models import Korisnik
from vlasnik import zadaci

ADRESA_POTVRDE = "http://testserver/vlasnik/potvrda/"


class LinkIzPozadineTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.korisnik = Korisnik.objects.create(username="ana", email="ana@example.com")

    def zatrazi(self, email, ip="192.0.2.10"):
        return self.client.post("/vlasnik/prijava/", {"email": email}, REMOTE_ADDR=ip)

    def test_zahtjev_ne_salje_e_mail_nego_stavlja_zadatak_u_red(self):
        with mock.patch("vlasnik.prijava.async_task") as zadatak:
            self.zatrazi("ana@example.com")
        self.assertEqual(mail.outbox, [])  # slanje (SMTP) nije u zahtjevu
        zadatak.assert_called_once()
        args, kwargs = zadatak.call_args
        self.assertEqual(args, ("vlasnik.zadaci.posalji_link_za_prijavu", self.korisnik.pk, ADRESA_POTVRDE))
        self.assertIs(kwargs.get("save"), False)

    def test_nepostojeca_adresa_stavlja_isti_zadatak_bez_korisnika(self):
        with mock.patch("vlasnik.prijava.async_task") as zadatak:
            self.zatrazi("nitko@example.com")
        args, _ = zadatak.call_args
        self.assertEqual(args, ("vlasnik.zadaci.posalji_link_za_prijavu", None, ADRESA_POTVRDE))

    def test_administrator_i_iskljucen_racun_kao_nepostojeca_adresa(self):
        Korisnik.objects.create(username="admin", email="admin@example.com", is_staff=True)
        Korisnik.objects.create(username="stari", email="stari@example.com", is_active=False)
        for email in ("admin@example.com", "stari@example.com"):
            with self.subTest(email=email), mock.patch("vlasnik.prijava.async_task") as zadatak:
                self.zatrazi(email)
                self.assertIsNone(zadatak.call_args.args[1])

    def test_isti_upiti_za_postojecu_i_nepostojecu_adresu(self):
        # Različite IP adrese, da evidencija ograničenja bude jednaka u oba zahtjeva.
        with mock.patch("vlasnik.prijava.async_task"):
            with CaptureQueriesContext(connection) as postojeca:
                prvi = self.zatrazi("ana@example.com", ip="192.0.2.21")
            with CaptureQueriesContext(connection) as nepostojeca:
                drugi = self.zatrazi("nitko@example.com", ip="192.0.2.22")
        self.assertEqual(prvi["Location"], drugi["Location"])
        self.assertEqual(len(postojeca), len(nepostojeca))

    def test_isti_upiti_i_sa_stvarnim_redom_zadataka(self):
        # Bez zamjene async_task (u testovima django-q radi sinkrono): zadatak se izvrši,
        # ali sam zadatak ne radimo ovdje, da se broje samo upiti zahtjeva i reda.
        with mock.patch.object(zadaci, "posalji_link_za_prijavu", lambda *a: None):
            with CaptureQueriesContext(connection) as postojeca:
                self.zatrazi("ana@example.com", ip="192.0.2.31")
            with CaptureQueriesContext(connection) as nepostojeca:
                self.zatrazi("nitko@example.com", ip="192.0.2.32")
        self.assertEqual(len(postojeca), len(nepostojeca))

    def test_token_ne_ostaje_u_tablicama_reda_zadataka(self):
        self.zatrazi("ana@example.com")
        self.assertEqual(len(mail.outbox), 1)
        token = mail.outbox[0].body.split("sesame=")[1].split()[0]
        self.assertFalse(OrmQ.objects.exists())
        for task in Task.objects.all():  # uspješan zadatak se ne sprema (save=False)
            self.assertNotIn(token, repr((task.args, task.kwargs, task.result)))
        self.assertFalse(Task.objects.exists())

    def test_link_iz_pozadinskog_zadatka_prijavljuje(self):
        self.zatrazi("ana@example.com")
        token = mail.outbox[0].body.split("sesame=")[1].split()[0]
        odgovor = self.client.post("/vlasnik/potvrda/", {"sesame": token})
        self.assertRedirects(odgovor, "/vlasnik/")
        self.assertIn("_auth_user_id", self.client.session)


class ZadatakSlanjaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.korisnik = Korisnik.objects.create(username="ana", email="ana@example.com")

    def test_bez_korisnika_ne_radi_nista(self):
        with CaptureQueriesContext(connection) as upiti:
            self.assertIsNone(zadaci.posalji_link_za_prijavu(None, ADRESA_POTVRDE))
        self.assertEqual(len(upiti), 0)
        self.assertEqual(mail.outbox, [])

    def test_salje_link_s_tokenom_koji_nastaje_u_zadatku(self):
        self.assertIsNone(zadaci.posalji_link_za_prijavu(self.korisnik.pk, ADRESA_POTVRDE))
        self.assertEqual(mail.outbox[0].to, ["ana@example.com"])
        self.assertIn(ADRESA_POTVRDE + "?sesame=", mail.outbox[0].body)

    def test_racun_koji_je_u_medjuvremenu_postao_administrator_ili_iskljucen(self):
        for izmjena in ({"is_staff": True}, {"is_superuser": True}, {"is_active": False}):
            with self.subTest(izmjena=izmjena):
                stanje = {"is_staff": False, "is_superuser": False, "is_active": True, **izmjena}
                Korisnik.objects.filter(pk=self.korisnik.pk).update(**stanje)
                zadaci.posalji_link_za_prijavu(self.korisnik.pk, ADRESA_POTVRDE)
                self.assertEqual(mail.outbox, [])

    def test_obrisan_korisnik(self):
        zadaci.posalji_link_za_prijavu(999999, ADRESA_POTVRDE)
        self.assertEqual(mail.outbox, [])

    def test_greska_pri_slanju_se_biljezi_i_ne_rusi_zadatak(self):
        with mock.patch("vlasnik.prijava.send_mail", side_effect=OSError("SMTP ne radi")):
            with self.assertLogs("vlasnik.prijava", level="ERROR"):
                self.assertIsNone(zadaci.posalji_link_za_prijavu(self.korisnik.pk, ADRESA_POTVRDE))
