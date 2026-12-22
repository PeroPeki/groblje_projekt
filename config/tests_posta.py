"""Filtar rezerviranih domena pri slanju e-maila (P-42, config/posta.py)."""

from unittest import mock

from django.core import mail
from django.core.mail import EmailMessage, send_mail
from django.core.mail.backends.locmem import EmailBackend as LocmemEmailBackend
from django.core.mail.backends.smtp import EmailBackend as SmtpEmailBackend
from django.test import SimpleTestCase, TestCase, override_settings

from config.posta import FiltarRezerviranihDomena, SmtpBezRezerviranihDomena, je_rezervirana
from config.tests_produkcija import pokreni_manage
from korisnici.models import Korisnik

# Adresa izvan rezerviranih domena; testovi je šalju samo u locmem, nikad stvarno.
STVARNA = "obitelj@primjer-groba.hr"


class LocmemBezRezerviranih(FiltarRezerviranihDomena, LocmemEmailBackend):
    """Isti filtar kao na hostingu, ali poruke idu u mail.outbox umjesto SMTP-a."""


FILTRIRANI_MAILERS = {"default": {"BACKEND": "config.tests_posta.LocmemBezRezerviranih"}}


class RezerviraneDomeneTest(SimpleTestCase):
    def test_rezervirane(self):
        for adresa in (
            "ana@example.com",
            "Ana <ana@example.com>",
            "ANA@EXAMPLE.COM",
            "ana@example.com.",
            "ana@demo.example.org",
            "ana@example.net",
            "ana@nesto.test",
            "ana@nesto.invalid",
            "ana@nesto.example",
            "ana@localhost",
            "bez-domene",
            "",
        ):
            with self.subTest(adresa=adresa):
                self.assertTrue(je_rezervirana(adresa))

    def test_stvarne(self):
        for adresa in (STVARNA, "ana@example.hr", "ana@notexample.com", "ana@example.com.hr", "ana@testiranje.hr"):
            with self.subTest(adresa=adresa):
                self.assertFalse(je_rezervirana(adresa))


@override_settings(MAILERS=FILTRIRANI_MAILERS)
class FiltarTest(SimpleTestCase):
    def test_poruka_samo_na_rezervirane_se_ne_salje_nego_biljezi(self):
        with self.assertLogs("config.posta", "INFO") as zapisi:
            poslano = send_mail("Naslov", "tajni-link-123", None, ["ana@example.com", "iva@demo.invalid"])
        self.assertEqual(poslano, 0)
        self.assertEqual(mail.outbox, [])
        zapis = "\n".join(zapisi.output)
        self.assertIn("demo.invalid, example.com", zapis)
        # Ni adresa ni tekst poruke (link za prijavu) ne idu u zapis.
        self.assertNotIn("ana@", zapis)
        self.assertNotIn("tajni-link-123", zapis)

    def test_stvarni_primatelj_dobiva_poruku_bez_rezerviranih(self):
        poruka = EmailMessage(
            "Naslov", "Tekst", None, to=[STVARNA, "ana@example.com"], cc=["iva@example.org"], bcc=["x@y.test"]
        )
        with self.assertLogs("config.posta", "INFO"):
            self.assertEqual(poruka.send(), 1)
        self.assertEqual(len(mail.outbox), 1)
        poslana = mail.outbox[0]
        self.assertEqual(poslana.recipients(), [STVARNA])
        self.assertNotIn("example", poslana.message().as_string())
        # Poruka pozivatelja ostaje nepromijenjena.
        self.assertEqual(poruka.to, [STVARNA, "ana@example.com"])

    def test_obicna_poruka_prolazi_bez_zapisa(self):
        with self.assertNoLogs("config.posta"):
            send_mail("Naslov", "Tekst", None, [STVARNA])
        self.assertEqual(len(mail.outbox), 1)

    def test_greska_filtra_ne_rusi_slanje(self):
        with mock.patch("config.posta.je_rezervirana", side_effect=RuntimeError("kvar")):
            with self.assertLogs("config.posta", "ERROR"):
                self.assertEqual(send_mail("Naslov", "Tekst", None, [STVARNA]), 0)
        self.assertEqual(mail.outbox, [])


@override_settings(MAILERS=FILTRIRANI_MAILERS)
class PozadinskiZadatakTest(TestCase):
    """Link za prijavu šalje pozadinski zadatak (S-5); filtar vrijedi i tamo."""

    def test_link_za_demo_racun_se_ne_salje(self):
        from vlasnik.zadaci import posalji_link_za_prijavu

        korisnik = Korisnik.objects.create(username="ana", email="ana@example.com")
        with self.assertLogs("config.posta", "INFO"):
            posalji_link_za_prijavu(korisnik.pk, "https://demo.example.com/vlasnik/potvrda/")
        self.assertEqual(mail.outbox, [])

    def test_link_za_stvarnu_adresu_se_salje(self):
        from vlasnik.zadaci import posalji_link_za_prijavu

        korisnik = Korisnik.objects.create(username="obitelj", email=STVARNA)
        posalji_link_za_prijavu(korisnik.pk, "https://demo.example.com/vlasnik/potvrda/")
        self.assertEqual([m.to for m in mail.outbox], [[STVARNA]])

    def test_prijava_kroz_pogled_ne_rusi_zahtjev(self):
        Korisnik.objects.create(username="ana", email="ana@example.com")
        odgovor = self.client.post("/vlasnik/prijava/", {"email": "ana@example.com"})
        self.assertLess(odgovor.status_code, 400)
        self.assertEqual(mail.outbox, [])


class SmtpFiltarTest(SimpleTestCase):
    def test_smtp_se_ne_spaja_kad_nema_stvarnih_primatelja(self):
        backend = SmtpBezRezerviranihDomena(alias="default", host="smtp.invalid", port=587, timeout=1)
        self.assertIsInstance(backend, SmtpEmailBackend)
        with mock.patch.object(SmtpEmailBackend, "open") as spajanje, self.assertLogs("config.posta", "INFO"):
            poslano = backend.send_messages([EmailMessage("Naslov", "Tekst", None, ["ana@example.com"])])
        self.assertEqual(poslano, 0)
        spajanje.assert_not_called()

    def test_hosting_koristi_filtrirani_smtp(self):
        procitaj = (
            "from django.conf import settings as s; "
            "print(s.MAILERS['default']['BACKEND'])"
        )
        rezultat = pokreni_manage("shell", "--no-imports", "-c", procitaj, EMAIL_HOST="smtp.example.com")
        self.assertEqual(rezultat.returncode, 0, rezultat.stderr)
        self.assertEqual(rezultat.stdout.strip(), "config.posta.SmtpBezRezerviranihDomena")

    def test_lokalno_ispis_u_terminal_bez_filtra(self):
        procitaj = "from django.conf import settings as s; print(s.MAILERS['default']['BACKEND'])"
        rezultat = pokreni_manage("shell", "--no-imports", "-c", procitaj)
        self.assertEqual(rezultat.returncode, 0, rezultat.stderr)
        self.assertEqual(rezultat.stdout.strip(), "django.core.mail.backends.console.EmailBackend")
