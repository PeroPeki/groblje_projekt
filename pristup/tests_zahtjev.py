"""Testovi zahtjeva za pristup (P-24)."""

import re
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.utils import timezone

from pristup.models import NeuspjeliPokusaj, ZahtjevZaPristup
from vlasnik.tests import VlasnickiDioBaza, napravi_grob

HTMX = {"HTTP_HX_REQUEST": "true"}
ADRESA = "/g/K7M4QX/zahtjev/"


class ZahtjevPosjetiteljaTest(VlasnickiDioBaza):
    """Posjetitelj bez lozinke traži pristup grobu K7M4QX (kontakt za prijavu je Ana)."""

    def setUp(self):
        self.client.logout()  # posjetitelj, ne vlasnica

    def posalji(self, ip="203.0.113.5", kod="K7M4QX", zaglavlja=None, **podaci):
        zadano = {"ime": "Petra Rođakinja", "email": "Petra@Example.com", "poruka": "Unuka sam Marijine sestre."}
        return self.client.post(
            f"/g/{kod}/zahtjev/", {**zadano, **podaci}, REMOTE_ADDR=ip, **(zaglavlja or {})
        )

    def test_zakljucani_ekran_vodi_na_zahtjev(self):
        odgovor = self.client.get("/g/K7M4QX/")
        self.assertEqual(odgovor.context["url_zahtjeva"], ADRESA)
        self.assertContains(odgovor, f'href="{ADRESA}"')

    def test_stranica_zahtjeva_ne_otkriva_pokojnike(self):
        odgovor = self.client.get(ADRESA)
        self.assertContains(odgovor, "Obitelj Probić")
        self.assertContains(odgovor, "Gradsko groblje Primjerovo")
        self.assertNotContains(odgovor, "Marija")
        self.assertNotContains(odgovor, "Polje X")
        self.assertNotIn("grob", odgovor.context)
        # Mamac za botove postoji, ali je skriven.
        self.assertContains(odgovor, 'name="web_adresa"')
        self.assertContains(odgovor, 'class="hidden" aria-hidden="true"')

    def test_zahtjev_se_sprema_i_vlasnik_dobiva_e_mail_bez_adrese_posjetitelja(self):
        odgovor = self.posalji()
        self.assertRedirects(odgovor, ADRESA + "?poslano=1")
        self.assertContains(self.client.get(ADRESA + "?poslano=1"), "Zahtjev je poslan.")

        zahtjev = ZahtjevZaPristup.objects.get(grob=self.grob)
        self.assertEqual(zahtjev.ime, "Petra Rođakinja")
        self.assertEqual(zahtjev.email, "petra@example.com")
        self.assertEqual(zahtjev.status, ZahtjevZaPristup.Status.NOVI)

        self.assertEqual(len(mail.outbox), 1)
        poruka = mail.outbox[0]
        self.assertEqual(poruka.to, ["ana@example.com"])
        self.assertIn("Obitelj Probić", poruka.subject)
        self.assertIn("Petra Rođakinja", poruka.body)
        self.assertIn("Unuka sam Marijine sestre.", poruka.body)
        self.assertIn("http://testserver/vlasnik/K7M4QX/zahtjevi/", poruka.body)
        self.assertNotIn("petra@example.com", poruka.body.lower())
        self.assertNotIn("&#x27;", poruka.body)  # obični tekst, bez HTML escapiranja

    def test_htmx_slanje_zamjenjuje_formu_porukom(self):
        odgovor = self.posalji(zaglavlja=HTMX)
        self.assertEqual(odgovor.status_code, 200)
        self.assertTemplateUsed(odgovor, "javno/_zahtjev.html")
        self.assertTemplateNotUsed(odgovor, "base.html")
        self.assertContains(odgovor, 'id="zahtjev"')
        self.assertContains(odgovor, "Zahtjev je poslan. Vlasnik će Vam se javiti.")

    def test_neispravni_podaci_se_odbijaju(self):
        for podaci in ({"ime": "   "}, {"email": "nije-adresa"}, {"poruka": "x" * 1001}):
            with self.subTest(podaci=podaci):
                self.assertEqual(self.posalji(**podaci).status_code, 400)
                htmx = self.posalji(zaglavlja=HTMX, **podaci)
                self.assertEqual(htmx.status_code, 200)  # HTMX ne umeće odgovore 4xx
                self.assertNotContains(htmx, "Zahtjev je poslan.")
        self.assertFalse(self.grob.zahtjevi_za_pristup.exists())
        self.assertEqual(mail.outbox, [])

    def test_ispunjen_mamac_izgleda_kao_uspjeh_ali_se_nista_ne_sprema(self):
        odgovor = self.posalji(web_adresa="http://spam.example.com")
        self.assertRedirects(odgovor, ADRESA + "?poslano=1")
        self.assertFalse(self.grob.zahtjevi_za_pristup.exists())
        self.assertEqual(mail.outbox, [])

    def test_cetvrti_zahtjev_s_iste_adrese_istog_dana_se_odbija(self):
        for _ in range(3):
            self.assertEqual(self.posalji().status_code, 302)
        odgovor = self.posalji()
        self.assertContains(odgovor, "Poslano je previše zahtjeva.", status_code=429)
        self.assertContains(self.posalji(zaglavlja=HTMX), "Poslano je previše zahtjeva.")
        self.assertEqual(self.grob.zahtjevi_za_pristup.count(), 3)
        self.assertEqual(len(mail.outbox), 3)
        # Druga adresa i drugi grob s iste adrese i dalje mogu.
        self.assertEqual(self.posalji(ip="203.0.113.6").status_code, 302)
        self.assertEqual(self.posalji(kod="AB2CD3").status_code, 302)

    def test_ogranicenje_vrijedi_24_sata(self):
        for _ in range(3):
            self.posalji()
        NeuspjeliPokusaj.objects.update(vrijeme=timezone.now() - timedelta(hours=24, minutes=1))
        self.assertEqual(self.posalji().status_code, 302)

    def test_najvise_20_zahtjeva_po_grobu_na_dan(self):
        for i in range(20):
            self.assertEqual(self.posalji(ip=f"198.51.100.{i + 1}").status_code, 302)
        self.assertEqual(self.posalji(ip="198.51.100.99").status_code, 429)
        self.assertEqual(ZahtjevZaPristup.objects.filter(grob=self.grob).count(), 20)

    def test_greska_pri_slanju_e_maila_ne_rusi_zahtjev(self):
        with mock.patch("pristup.views.send_mail", side_effect=OSError("SMTP ne radi")):
            with self.assertLogs("pristup.views", level="ERROR"):
                odgovor = self.posalji()
        self.assertRedirects(odgovor, ADRESA + "?poslano=1")
        self.assertTrue(self.grob.zahtjevi_za_pristup.exists())

    def test_tko_vec_ima_pristup_ide_na_grob(self):
        self.client.post("/g/K7M4QX/", {"lozinka": "stara-lozinka"})
        self.assertRedirects(self.client.get(ADRESA), "/g/K7M4QX/", fetch_redirect_response=False)

    def test_nepostojeca_plocica_izgleda_kao_i_inace(self):
        odgovor = self.posalji(kod="ZZZZZ9")
        self.assertTemplateUsed(odgovor, "aktivacija/unos_koda.html")
        self.assertEqual(ZahtjevZaPristup.objects.count(), 1)  # samo Borisov iz pripreme
        self.assertEqual(mail.outbox, [])


class ZahtjeviVlasnikaTest(VlasnickiDioBaza):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.zahtjev = ZahtjevZaPristup.objects.create(
            grob=cls.grob, ime="Petra Rođakinja", email="petra@example.com", poruka="Unuka sam."
        )

    def odobri(self, zahtjev=None):
        return self.client.post(f"/vlasnik/K7M4QX/zahtjevi/{(zahtjev or self.zahtjev).pk}/odobri/")

    def odbij(self, zahtjev=None):
        return self.client.post(f"/vlasnik/K7M4QX/zahtjevi/{(zahtjev or self.zahtjev).pk}/odbij/")

    def test_popis_prikazuje_samo_zahtjeve_ovog_groba(self):
        odgovor = self.client.get("/vlasnik/K7M4QX/zahtjevi/")
        self.assertContains(odgovor, "Petra Rođakinja")
        self.assertContains(odgovor, "petra@example.com")
        self.assertContains(odgovor, "Pošalji obiteljski link")
        self.assertNotContains(odgovor, "Rođak Primjerić")
        self.assertContains(self.client.get("/vlasnik/"), "/vlasnik/K7M4QX/zahtjevi/")

    def test_odobrenje_salje_obiteljski_link_koji_radi(self):
        self.assertRedirects(self.odobri(), "/vlasnik/K7M4QX/zahtjevi/")
        self.zahtjev.refresh_from_db()
        self.assertEqual(self.zahtjev.status, ZahtjevZaPristup.Status.ODOBREN)

        self.assertEqual(len(mail.outbox), 1)
        poruka = mail.outbox[0]
        self.assertEqual(poruka.to, ["petra@example.com"])
        link = re.search(r"http://testserver(/g/K7M4QX/o/[A-Za-z0-9_-]{43}/)", poruka.body).group(1)
        self.assertEqual(
            link, self.client.get("/vlasnik/K7M4QX/postavke/").context["obiteljski_link"].removeprefix("http://testserver")
        )

        posjetiteljica = self.client_class()
        stranica = posjetiteljica.get(link, follow=True)
        self.assertContains(stranica, "Marija Probić")

    def test_dvostruko_odobrenje_salje_samo_jedan_e_mail(self):
        self.odobri()
        odgovor = self.client.get(self.odobri()["Location"])
        self.assertContains(odgovor, "već riješen")
        self.assertEqual(len(mail.outbox), 1)

    def test_odbijanje_ne_obavjestava_posjetitelja(self):
        self.assertRedirects(self.odbij(), "/vlasnik/K7M4QX/zahtjevi/")
        self.zahtjev.refresh_from_db()
        self.assertEqual(self.zahtjev.status, ZahtjevZaPristup.Status.ODBIJEN)
        self.assertEqual(mail.outbox, [])
        # Odbijeni se više ne može odobriti.
        self.odobri()
        self.zahtjev.refresh_from_db()
        self.assertEqual(self.zahtjev.status, ZahtjevZaPristup.Status.ODBIJEN)
        self.assertEqual(mail.outbox, [])

    def test_greska_pri_slanju_ostavlja_zahtjev_novim(self):
        with mock.patch("vlasnik.zahtjevi.send_mail", side_effect=OSError("SMTP ne radi")):
            with self.assertLogs("vlasnik.zahtjevi", level="ERROR"):
                odgovor = self.client.get(self.odobri()["Location"])
        self.assertContains(odgovor, "E-mail nije poslan.")
        self.zahtjev.refresh_from_db()
        self.assertEqual(self.zahtjev.status, ZahtjevZaPristup.Status.NOVI)

    def test_tudji_zahtjev_kroz_vlastiti_grob_vraca_404(self):
        for radnja in (self.odobri, self.odbij):
            with self.subTest(radnja=radnja.__name__):
                self.assertEqual(radnja(self.borisov_zahtjev).status_code, 404)
        self.borisov_zahtjev.refresh_from_db()
        self.assertEqual(self.borisov_zahtjev.status, ZahtjevZaPristup.Status.NOVI)
        self.assertEqual(mail.outbox, [])

    def test_zahtjeve_groba_vidi_samo_njegov_kontakt_za_prijavu(self):
        self.client.force_login(self.boris)
        self.assertEqual(self.client.get("/vlasnik/K7M4QX/zahtjevi/").status_code, 404)
        self.client.logout()
        odgovor = self.client.get("/vlasnik/K7M4QX/zahtjevi/")
        self.assertTrue(odgovor["Location"].startswith("/vlasnik/prijava/"))

    def test_zahtjevi_drugog_vlastitog_groba_su_odvojeni(self):
        drugi = napravi_grob("DR2GB3", self.ana, naziv="Obitelj Horvat")
        ZahtjevZaPristup.objects.create(grob=drugi, ime="Netko Drugi", email="drugi@example.com")
        self.assertNotContains(self.client.get("/vlasnik/K7M4QX/zahtjevi/"), "Netko Drugi")
