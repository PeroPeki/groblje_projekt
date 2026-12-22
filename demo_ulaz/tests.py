"""Testovi ulaza u javni demo (/demo/), zaštite demoa i dnevnog vraćanja.

Demo se puni pravom funkcijom jezgra.demo.napuni, ali bez medija (dodaj_medij je
lažiran), da testovi ne obrađuju slike i video.
"""

import json
from unittest import mock
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django_q.models import Schedule

from jezgra import demo
from jezgra.models import Grob, Partner, Plocica, SerijaPlocica
from korisnici.models import Korisnik
from knjiga.models import PorukaSjecanja
from mediji.models import Medij
from pristup.models import NeuspjeliPokusaj, ZahtjevZaPristup
from pristup.obiteljski_link import aktivni_link

from . import racuni, zadaci

TRAKA = "Ovo je demo s izmišljenim podacima"
NIJE_MOGUCE = "U demou nije moguće"


def napuni_bez_medija(**kwargs):
    with mock.patch("jezgra.demo.dodaj_medij"):
        return demo.napuni(**kwargs)


def ne_demo_grob(kod, korisnik):
    """Obični grob (partner bez demo oznake), za provjeru da zaštita ne dira ništa izvan demoa."""
    partner = Partner.objects.create(naziv="Pravo groblje (test)")
    serija = SerijaPlocica.objects.create(partner=partner, oznaka="TEST-NE-DEMO", broj_komada=1)
    plocica = Plocica.objects.create(serija=serija, kod=kod, aktivacijski_kod_hash="!", status=Plocica.Status.AKTIVIRANA)
    grob = Grob(plocica=plocica, partner=partner, naziv="Obitelj Obična", vlasnik_ime="Ivo Običan", kontakt_za_prijavu=korisnik)
    grob.postavi_lozinku("obicna-lozinka")
    grob.save()
    return grob


@override_settings(DEMO_ULAZ=True)
class DemoBaza(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEMO_ULAZ=True):
            napuni_bez_medija()
        cls.grob = racuni.glavni_grob()
        cls.kod = cls.grob.plocica.kod
        emailovi = racuni.demo_emailovi()
        cls.vlasnik = Korisnik.objects.get(email=emailovi[racuni.VLASNIK])
        cls.partner_korisnik = Korisnik.objects.get(email=emailovi[racuni.PARTNER])

    def udji(self, uloga="vlasnik", klijent=None):
        return (klijent or self.client).post(reverse(f"demo_ulaz:{uloga}"))

    def prijavljeni(self, klijent=None):
        klijent = klijent or self.client
        return Korisnik.objects.filter(pk=klijent.session.get("_auth_user_id")).first()


class IskljucenDemo(DemoBaza):
    """Uz DEMO_ULAZ=False ništa od demo ulaza ne postoji."""

    @override_settings(DEMO_ULAZ=False)
    def test_stranice_su_404(self):
        self.assertEqual(self.client.get(reverse("demo_ulaz:ulaz")).status_code, 404)
        self.assertEqual(self.udji("vlasnik").status_code, 404)
        self.assertEqual(self.udji("partner").status_code, 404)
        self.assertIsNone(self.prijavljeni())

    @override_settings(DEMO_ULAZ=False)
    def test_nema_trake_ni_zastite(self):
        self.client.force_login(self.vlasnik)
        odgovor = self.client.get(reverse("vlasnik:popis"))
        self.assertNotContains(odgovor, TRAKA)
        odgovor = self.client.post(reverse("vlasnik:postavke_lozinka", kwargs={"kod": self.kod}), {})
        self.assertEqual(odgovor.status_code, 400)  # do pogleda je stiglo (prazna forma)

    @override_settings(DEMO_ULAZ=False)
    def test_raspored_ne_dira_demo(self):
        with mock.patch("jezgra.demo.napuni") as napuni:
            self.assertEqual(zadaci.vrati_demo(), "isključeno")
        napuni.assert_not_called()


class StranicaDemoa(DemoBaza):
    def test_prikazuje_grob_lozinku_i_gumbe(self):
        odgovor = self.client.get(reverse("demo_ulaz:ulaz"))
        self.assertContains(odgovor, reverse("pristup:grob", kwargs={"kod": self.kod}))
        self.assertContains(odgovor, "Obitelj Kovačić")
        self.assertTrue(self.grob.provjeri_lozinku(odgovor.context["lozinka"]))
        self.assertContains(odgovor, odgovor.context["lozinka"])
        self.assertContains(odgovor, f'action="{reverse("demo_ulaz:vlasnik")}"')
        self.assertContains(odgovor, f'action="{reverse("demo_ulaz:partner")}"')
        self.assertContains(odgovor, "csrfmiddlewaretoken", count=2)
        self.assertIn("no-store", odgovor["Cache-Control"])

    def test_neaktivirana_plocica_s_tocnim_kodom(self):
        kod, aktivacijski = self.client.get(reverse("demo_ulaz:ulaz")).context["neaktivirana"]
        plocica = Plocica.objects.get(kod=kod)
        self.assertEqual(plocica.status, Plocica.Status.NEAKTIVIRANA)
        self.assertEqual(plocica.serija.partner.napomena, demo.OZNAKA_DEMO)
        self.assertTrue(plocica.provjeri_aktivacijski_kod(aktivacijski))

    def test_bez_slobodnih_plocica(self):
        Plocica.objects.filter(status=Plocica.Status.NEAKTIVIRANA).update(status=Plocica.Status.AKTIVIRANA)
        odgovor = self.client.get(reverse("demo_ulaz:ulaz"))
        self.assertIsNone(odgovor.context["neaktivirana"])
        self.assertContains(odgovor, "Sve demo pločice su danas već aktivirane")

    def test_lozinka_se_ne_prikazuje_ako_nije_demo_lozinka(self):
        self.grob.postavi_lozinku("neka-druga-lozinka")
        self.grob.save()
        odgovor = self.client.get(reverse("demo_ulaz:ulaz"))
        self.assertEqual(odgovor.context["lozinka"], "")
        self.assertNotContains(odgovor, demo.demo_lozinka())

    def test_lozinka_i_kodovi_nisu_spremljeni_citljivo(self):
        lozinka = demo.demo_lozinka()
        self.assertFalse(Grob.objects.filter(lozinka_hash__contains=lozinka).exists())
        for plocica in Plocica.objects.all():
            self.assertNotIn(demo.demo_aktivacijski_kod(plocica.kod), plocica.aktivacijski_kod_hash)

    def test_bez_demoa(self):
        Grob.objects.all().delete()
        odgovor = self.client.get(reverse("demo_ulaz:ulaz"))
        self.assertContains(odgovor, "Demo trenutačno nije pripremljen")
        self.assertNotContains(odgovor, 'action="/demo/vlasnik/"')


class UlazKaoDemo(DemoBaza):
    def test_vlasnik(self):
        odgovor = self.udji("vlasnik")
        self.assertRedirects(odgovor, reverse("vlasnik:popis"))
        self.assertEqual(self.prijavljeni(), self.vlasnik)
        self.assertLessEqual(self.client.session.get_expiry_age(), settings.DEMO_PRIJAVA_SEKUNDI)
        self.assertContains(self.client.get(reverse("vlasnik:popis")), "Obitelj Kovačić")

    def test_partner(self):
        odgovor = self.udji("partner")
        self.assertRedirects(odgovor, reverse("partneri:pregled"))
        self.assertEqual(self.prijavljeni(), self.partner_korisnik)

    def test_samo_post_i_csrf(self):
        self.assertEqual(self.client.get(reverse("demo_ulaz:vlasnik")).status_code, 405)
        klijent = Client(enforce_csrf_checks=True)
        self.assertEqual(self.udji("vlasnik", klijent).status_code, 403)
        self.assertIsNone(self.prijavljeni(klijent))

    def test_id_iz_zahtjeva_se_ne_gleda(self):
        admin = Korisnik.objects.create_superuser("admin@example.com", "admin@example.com", "x")
        self.client.post(reverse("demo_ulaz:vlasnik"), {"korisnik": admin.pk, "id": admin.pk, "email": admin.email})
        self.assertEqual(self.prijavljeni(), self.vlasnik)

    def test_administrator_s_demo_emailom_ne_ulazi(self):
        Korisnik.objects.filter(pk=self.vlasnik.pk).update(is_superuser=True, is_staff=True)
        self.udji("vlasnik")
        self.assertIsNone(self.prijavljeni())
        Korisnik.objects.filter(pk=self.partner_korisnik.pk).update(is_staff=True)
        self.udji("partner")
        self.assertIsNone(self.prijavljeni())

    def test_iskljucen_racun_ne_ulazi(self):
        Korisnik.objects.filter(pk=self.vlasnik.pk).update(is_active=False)
        self.udji("vlasnik")
        self.assertIsNone(self.prijavljeni())

    def test_racun_s_pravim_grobom_ne_ulazi(self):
        ne_demo_grob("NDM234", self.vlasnik)
        self.udji("vlasnik")
        self.assertIsNone(self.prijavljeni())

    def test_bez_demo_oznake_nema_ulaza(self):
        # Isti e-mailovi, ali partner nije demo (npr. netko je u adminu promijenio napomenu).
        Partner.objects.filter(napomena=demo.OZNAKA_DEMO).update(napomena="")
        self.udji("vlasnik")
        self.assertIsNone(self.prijavljeni())
        self.udji("partner")
        self.assertIsNone(self.prijavljeni())

    def test_obicni_korisnik_ostaje_ono_sto_jest(self):
        # Gumb ne može prijaviti nijedan ne-demo račun: samo onaj s e-mailom iz sadrzaj.json.
        obicni = Korisnik.objects.create_user("obicni@example.com", "obicni@example.com")
        ne_demo_grob("NDM235", obicni)
        self.udji("vlasnik")
        self.assertEqual(self.prijavljeni(), self.vlasnik)

    def test_ogranicenje_pokusaja(self):
        najvise, _prozor = settings.OGRANICENJA_POKUSAJA["demo_ulaz"]["po_ip_ukupno"]
        for i in range(najvise):
            uloga = "vlasnik" if i % 2 else "partner"
            self.assertEqual(self.udji(uloga).status_code, 302)
        self.client.logout()
        odgovor = self.udji("vlasnik")
        self.assertEqual(odgovor.status_code, 429)
        self.assertIsNone(self.prijavljeni())
        self.assertEqual(
            NeuspjeliPokusaj.objects.filter(vrsta=NeuspjeliPokusaj.Vrsta.DEMO_ULAZ).count(), najvise
        )


class TrakaDemoa(DemoBaza):
    def test_traka_za_demo_racun(self):
        self.udji("vlasnik")
        self.assertContains(self.client.get(reverse("vlasnik:popis")), TRAKA)
        self.assertContains(self.client.get(reverse("pristup:grob", kwargs={"kod": self.kod})), TRAKA)
        self.udji("partner")
        self.assertContains(self.client.get(reverse("partneri:pregled")), TRAKA)

    def test_nema_trake_za_ostale(self):
        self.assertNotContains(self.client.get(reverse("pocetna")), TRAKA)
        obicni = Korisnik.objects.create_user("obicni@example.com", "obicni@example.com")
        self.client.force_login(obicni)
        self.assertNotContains(self.client.get(reverse("vlasnik:popis")), TRAKA)


class ZastitaDemoa(DemoBaza):
    def setUp(self):
        super().setUp()
        self.udji("vlasnik")
        self.pokojnik = self.grob.pokojnici.first()

    def url(self, naziv, **kwargs):
        return reverse(naziv, kwargs={"kod": self.kod, **kwargs})

    def test_upload_odbijen(self):
        podaci = json.dumps({"pokojnik_id": self.pokojnik.pk, "naziv": "a.jpg", "vrsta": "image/jpeg", "velicina": 1000})
        for adresa in (self.url("vlasnik:mediji_priprema"), reverse("mediji:carobnjak_priprema", kwargs={"kod": self.kod})):
            odgovor = self.client.post(adresa, podaci, content_type="application/json")
            self.assertEqual(odgovor.status_code, 403)
            self.assertIn(NIJE_MOGUCE, odgovor.json()["greska"])
        self.assertFalse(Medij.objects.exists())

    def test_upload_odbijen_i_bez_prijave_u_carobnjaku(self):
        self.client.logout()
        odgovor = self.client.post(reverse("mediji:carobnjak_priprema", kwargs={"kod": self.kod}), "{}", content_type="application/json")
        self.assertEqual(odgovor.status_code, 403)

    def test_poslano_odbijeno(self):
        medij = Medij.objects.create(pokojnik=self.pokojnik, vrsta=Medij.Vrsta.SLIKA, status=Medij.Status.CEKA_UPLOAD, kljuc_izvornika="x")
        odgovor = self.client.post(self.url("vlasnik:medij_poslano", medij_id=medij.pk))
        self.assertEqual(odgovor.status_code, 403)
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.CEKA_UPLOAD)

    def test_odobravanje_zahtjeva_ne_salje_email(self):
        zahtjev = ZahtjevZaPristup.objects.create(grob=self.grob, ime="Netko", email="netko@example.org")
        odgovor = self.client.post(self.url("vlasnik:zahtjev_odobri", zahtjev_id=zahtjev.pk), follow=True)
        self.assertRedirects(odgovor, self.url("vlasnik:zahtjevi"))
        self.assertContains(odgovor, NIJE_MOGUCE)
        self.assertEqual(mail.outbox, [])
        zahtjev.refresh_from_db()
        self.assertEqual(zahtjev.status, ZahtjevZaPristup.Status.NOVI)

    def test_lozinka_groba_ostaje(self):
        podaci = {"lozinka": "nova-lozinka-1", "lozinka2": "nova-lozinka-1"}
        odgovor = self.client.post(self.url("vlasnik:postavke_lozinka"), podaci, follow=True)
        self.assertRedirects(odgovor, self.url("vlasnik:postavke"))
        self.assertContains(odgovor, NIJE_MOGUCE)
        self.grob.refresh_from_db()
        self.assertTrue(self.grob.provjeri_lozinku(demo.demo_lozinka()))

    def test_naziv_groba_ostaje(self):
        # Po nazivu napuni_demo grobu vraća isti kod pločice.
        odgovor = self.client.post(self.url("vlasnik:postavke_naziv"), {"naziv": "Drugi naziv"})
        self.assertRedirects(odgovor, self.url("vlasnik:postavke"), fetch_redirect_response=False)
        self.grob.refresh_from_db()
        self.assertEqual(self.grob.naziv, "Obitelj Kovačić")

    def test_obiteljski_link_odjava_uredjaja_i_javni_prikaz_ostaju(self):
        token = aktivni_link(self.grob).token
        verzija = self.grob.verzija_pristupa
        self.client.post(self.url("vlasnik:ponisti_obiteljski_link"))
        self.client.post(self.url("vlasnik:odjavi_uredjaje"))
        odgovor = self.client.post(self.url("vlasnik:javni_prikaz"), {"javni_prikaz": "da", "potvrda": "da"}, HTTP_HX_REQUEST="true")
        self.assertEqual(odgovor.status_code, 200)
        self.assertEqual(odgovor["HX-Redirect"], self.url("vlasnik:postavke"))
        self.grob.refresh_from_db()
        self.assertEqual(aktivni_link(self.grob).token, token)
        self.assertEqual(self.grob.verzija_pristupa, verzija)
        self.assertFalse(self.grob.javni_prikaz)

    def test_brisanje_pokojnika_i_medija_odbijeno(self):
        medij = Medij.objects.create(pokojnik=self.pokojnik, vrsta=Medij.Vrsta.SLIKA, status=Medij.Status.GOTOV, kljuc_izvornika="x")
        odgovor = self.client.post(self.url("vlasnik:medij_obrisi", medij_id=medij.pk))
        self.assertRedirects(odgovor, self.url("vlasnik:mediji", pokojnik_id=self.pokojnik.pk), fetch_redirect_response=False)
        odgovor = self.client.post(self.url("vlasnik:pokojnik_obrisi", pokojnik_id=self.pokojnik.pk))
        self.assertRedirects(odgovor, self.url("vlasnik:pokojnik", pokojnik_id=self.pokojnik.pk), fetch_redirect_response=False)
        self.assertTrue(Medij.objects.filter(pk=medij.pk).exists())
        self.assertTrue(self.grob.pokojnici.filter(pk=self.pokojnik.pk).exists())

    def test_tekst_i_poruke_smiju(self):
        p = self.pokojnik
        podaci = {"ime": p.ime, "prezime": p.prezime, "biografija": "Uredio posjetitelj demoa."}
        odgovor = self.client.post(self.url("vlasnik:pokojnik", pokojnik_id=p.pk), podaci)
        self.assertEqual(odgovor.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.biografija, "Uredio posjetitelj demoa.")
        poruka = PorukaSjecanja.objects.filter(pokojnik__grob=self.grob, status=PorukaSjecanja.Status.NA_CEKANJU).first()
        self.client.post(self.url("vlasnik:poruka_odobri", poruka_id=poruka.pk))
        poruka.refresh_from_db()
        self.assertEqual(poruka.status, PorukaSjecanja.Status.ODOBRENA)

    def test_bez_prijave_vlasnicki_dio_salje_na_prijavu(self):
        self.client.logout()
        odgovor = self.client.post(self.url("vlasnik:postavke_lozinka"), {})
        self.assertEqual(odgovor.status_code, 302)
        self.assertTrue(odgovor["Location"].startswith(reverse("vlasnik:prijava")))

    def test_zastita_ne_dira_grobove_izvan_demoa(self):
        obicni = Korisnik.objects.create_user("obicni@example.com", "obicni@example.com")
        grob = ne_demo_grob("NDM236", obicni)
        self.client.force_login(obicni)
        podaci = {"lozinka": "nova-lozinka-1", "lozinka2": "nova-lozinka-1"}
        odgovor = self.client.post(reverse("vlasnik:postavke_lozinka", kwargs={"kod": grob.plocica.kod}), podaci)
        self.assertEqual(odgovor.status_code, 302)
        grob.refresh_from_db()
        self.assertTrue(grob.provjeri_lozinku("nova-lozinka-1"))


class DnevnoVracanje(DemoBaza):
    def test_raspored_postoji(self):
        raspored = Schedule.objects.get(func="demo_ulaz.zadaci.vrati_demo")
        self.assertEqual(raspored.schedule_type, Schedule.DAILY)
        self.assertEqual(raspored.repeats, -1)
        self.assertEqual(raspored.next_run.astimezone(ZoneInfo("Europe/Zagreb")).hour, 4)

    def test_vraca_demo_s_istim_kodovima_i_ne_dira_ostalo(self):
        obicni = Korisnik.objects.create_user("obicni@example.com", "obicni@example.com")
        obicni_grob = ne_demo_grob("NDM237", obicni)
        kodovi = set(Plocica.objects.filter(serija__partner__napomena=demo.OZNAKA_DEMO).values_list("kod", flat=True))
        self.grob.pokojnici.update(biografija="Promijenio posjetitelj")
        # Posjetitelj je na demo pločici aktivirao grob istog naziva: kod ostaje pravom demo grobu.
        slobodna = Plocica.objects.filter(serija__partner__napomena=demo.OZNAKA_DEMO, status=Plocica.Status.NEAKTIVIRANA).first()
        Plocica.objects.filter(pk=slobodna.pk).update(status=Plocica.Status.AKTIVIRANA)
        posjetiteljev = Grob(plocica=slobodna, partner=self.grob.partner, naziv="Obitelj Kovačić", vlasnik_ime="Posjetitelj", kontakt_za_prijavu=obicni)
        posjetiteljev.postavi_lozinku("posjetiteljeva")
        posjetiteljev.save()

        with mock.patch("jezgra.demo.dodaj_medij"):
            self.assertEqual(zadaci.vrati_demo(), "vraćeno")

        self.assertEqual(
            set(Plocica.objects.filter(serija__partner__napomena=demo.OZNAKA_DEMO).values_list("kod", flat=True)), kodovi
        )
        grob = Grob.objects.get(plocica__kod=self.kod)
        self.assertEqual(grob.naziv, "Obitelj Kovačić")
        self.assertNotIn("Promijenio posjetitelj", list(grob.pokojnici.values_list("biografija", flat=True)))
        self.assertTrue(grob.provjeri_lozinku(demo.demo_lozinka()))
        self.assertFalse(Grob.objects.filter(pk=posjetiteljev.pk).exists())  # demo grob posjetitelja se briše
        self.assertTrue(Grob.objects.filter(pk=obicni_grob.pk, naziv="Obitelj Obična").exists())
        self.assertTrue(Korisnik.objects.filter(pk=self.vlasnik.pk).exists())

    def test_greska_se_biljezi_i_ne_rusi(self):
        with mock.patch("jezgra.demo.napuni", side_effect=demo.GreskaDemo("sukob")):
            with self.assertLogs("demo_ulaz.zadaci", "ERROR"):
                self.assertEqual(zadaci.vrati_demo(), "greška")

    def test_aktivacijski_kodovi_isti_nakon_vracanja(self):
        prije = self.client.get(reverse("demo_ulaz:ulaz")).context["neaktivirana"]
        napuni_bez_medija()
        poslije = self.client.get(reverse("demo_ulaz:ulaz")).context["neaktivirana"]
        self.assertEqual(prije, poslije)
        self.assertTrue(Plocica.objects.get(kod=poslije[0]).provjeri_aktivacijski_kod(poslije[1]))


class IzvedeneTajne(TestCase):
    def test_lozinka_prolazi_pravila_i_ovisi_o_kljucu(self):
        from jezgra.lozinke import provjeri_lozinku_groba

        lozinka = demo.demo_lozinka()
        provjeri_lozinku_groba(lozinka)
        with override_settings(SECRET_KEY="drugi-kljuc-" + "x" * 40):
            self.assertNotEqual(demo.demo_lozinka(), lozinka)

    def test_aktivacijski_kod_iz_abecede(self):
        from jezgra.kodovi import ABECEDA, DULJINA_AKTIVACIJSKOG_KODA

        kod = demo.demo_aktivacijski_kod("ABC234")
        self.assertEqual(len(kod), DULJINA_AKTIVACIJSKOG_KODA)
        self.assertTrue(set(kod) <= set(ABECEDA))
        self.assertNotEqual(kod, demo.demo_aktivacijski_kod("ABC235"))

    def test_bez_demo_ulaza_tajne_su_slucajne(self):
        rezultat = napuni_bez_medija()
        lozinke = {r.lozinka for r in rezultat.retci if r.lozinka}
        self.assertNotIn(demo.demo_lozinka(), lozinke)
        for redak in rezultat.retci:
            if redak.aktivacijski_kod:
                self.assertNotEqual(redak.aktivacijski_kod, demo.demo_aktivacijski_kod(redak.kod))
