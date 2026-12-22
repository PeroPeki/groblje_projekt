"""Gumb „Prijavi” i obrada prijava u adminu (P-34)."""

from datetime import timedelta
from unittest import mock

from django.contrib.admin.sites import site
from django.core import mail
from django.test import override_settings
from django.utils import timezone

from jezgra.models import Pokojnik
from knjiga.models import PorukaSjecanja, PrijavaSadrzaja
from korisnici.models import Korisnik
from mediji.models import Medij
from pristup.models import NeuspjeliPokusaj

from .tests_knjiga import KnjigaBaza

Razlog = PrijavaSadrzaja.Razlog


@override_settings(PRIJAVE_EMAIL="prijave@example.com")
class PrijavaTest(KnjigaBaza):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.slika = Medij.objects.create(pokojnik=cls.pokojnik, vrsta="slika", status="gotov", datoteka="grobovi/t/slika.webp", slicica="grobovi/t/slicica.webp", opis="Na moru")
        cls.poruka = PorukaSjecanja.objects.create(
            pokojnik=cls.pokojnik, ime_autora="Ivka", tekst="Mir", status="odobrena"
        )

    def setUp(self):
        self.uredjaj = self.posjetitelj()

    def adresa(self, upit=""):
        return f"/g/K7M4QX/{self.pokojnik.pk}/prijavi/{upit}"

    def prijavi(self, upit="", uredjaj=None, **podaci):
        podaci = {"razlog": Razlog.NA_SLICI_SAM, "opis": "To sam ja.", "email_prijavitelja": "", **podaci}
        return (uredjaj or self.uredjaj).post(self.adresa(upit), podaci)

    def test_prijava_slike_stize_u_admin_i_e_mailom(self):
        self.assertContains(self.uredjaj.get(self.adresa(f"?medij={self.slika.pk}")), "Prijavljujete sliku")
        odgovor = self.prijavi(f"?medij={self.slika.pk}", email_prijavitelja="osoba@example.com")
        self.assertRedirects(odgovor, f"/g/K7M4QX/{self.pokojnik.pk}/prijavi/poslano/")
        prijava = PrijavaSadrzaja.objects.get()
        self.assertEqual(prijava.medij, self.slika)
        self.assertIsNone(prijava.poruka)
        self.assertEqual(prijava.email_prijavitelja, "osoba@example.com")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["prijave@example.com"])
        self.assertIn(f"/admin/knjiga/prijavasadrzaja/{prijava.pk}/change/", mail.outbox[0].body)
        self.assertContains(self.uredjaj.get(odgovor["Location"]), "Hvala, prijava je poslana.")

    def test_prijava_poruke_i_profila(self):
        self.prijavi(f"?poruka={self.poruka.pk}", razlog=Razlog.UVREDLJIV)
        self.prijavi(razlog=Razlog.NETOCAN)
        poruka, profil = PrijavaSadrzaja.objects.order_by("pk")
        self.assertEqual(poruka.poruka, self.poruka)
        self.assertIsNone(profil.poruka)
        self.assertIsNone(profil.medij)

    def test_ne_moze_se_prijaviti_ono_sto_posjetitelj_ne_vidi(self):
        tudji = Medij.objects.create(pokojnik=self.borisov_pokojnik, vrsta="slika", status="gotov", datoteka="grobovi/t/slika.webp", slicica="grobovi/t/slicica.webp")
        u_obradi = Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="u_obradi")
        skriven = Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="gotov", datoteka="grobovi/t/slika.webp", slicica="grobovi/t/slicica.webp", skriven=True)
        na_cekanju = PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora="A", tekst="B")
        for upit in (
            f"?medij={tudji.pk}",
            f"?medij={u_obradi.pk}",
            f"?medij={skriven.pk}",
            "?medij=999999",
            "?medij=abc",
            "?medij=1e3",
            f"?poruka={na_cekanju.pk}",
            f"?medij={self.slika.pk}&poruka={self.poruka.pk}",
        ):
            with self.subTest(upit=upit):
                self.assertEqual(self.uredjaj.get(self.adresa(upit)).status_code, 404)
                self.assertEqual(self.prijavi(upit).status_code, 404)
        self.assertFalse(PrijavaSadrzaja.objects.exists())

    def test_bez_pristupa_zakljucani_ekran_i_nema_prijave(self):
        stranac = self.client_class()
        odgovor = stranac.get(self.adresa(f"?medij={self.slika.pk}"))
        self.assertTemplateUsed(odgovor, "javno/zakljucano.html")
        self.assertNotContains(odgovor, "Marija")
        self.prijavi(f"?medij={self.slika.pk}", uredjaj=stranac)
        self.assertFalse(PrijavaSadrzaja.objects.exists())
        # Nakon lozinke posjetitelj se vraća na istu formu.
        odgovor = stranac.post(self.adresa(f"?medij={self.slika.pk}"), {"lozinka": "stara-lozinka"})
        self.assertRedirects(odgovor, self.adresa(f"?medij={self.slika.pk}"))

    def test_greske_forme_i_mamac(self):
        self.assertEqual(self.prijavi(razlog="nesto").status_code, 400)
        self.assertEqual(self.prijavi(email_prijavitelja="nije-email").status_code, 400)
        self.prijavi(web_stranica="http://spam.example.com")
        self.assertFalse(PrijavaSadrzaja.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_ogranicenje_po_ip_adresi(self):
        for _ in range(5):
            self.assertEqual(self.prijavi().status_code, 302)
        self.assertEqual(self.prijavi().status_code, 429)
        self.assertEqual(PrijavaSadrzaja.objects.count(), 5)
        NeuspjeliPokusaj.objects.update(vrijeme=timezone.now() - timedelta(minutes=61))
        self.assertEqual(self.prijavi().status_code, 302)

    @override_settings(PRIJAVE_EMAIL="")
    def test_bez_adrese_prijava_ostaje_u_adminu(self):
        with self.assertLogs("knjiga.views", "WARNING"):
            self.assertEqual(self.prijavi().status_code, 302)
        self.assertEqual(PrijavaSadrzaja.objects.count(), 1)
        self.assertEqual(mail.outbox, [])

    def test_greska_pri_slanju_ne_rusi_zahtjev(self):
        with (
            mock.patch("knjiga.views.send_mail", side_effect=OSError("SMTP ne radi")),
            self.assertLogs("knjiga.views", "ERROR"),
        ):
            self.assertEqual(self.prijavi().status_code, 302)
        self.assertEqual(PrijavaSadrzaja.objects.count(), 1)

    def test_link_prijavi_na_profilu_i_uz_poruke(self):
        odgovor = self.profil(self.uredjaj)
        self.assertContains(odgovor, f'href="/g/K7M4QX/{self.pokojnik.pk}/prijavi/"')
        self.assertContains(odgovor, f'href="/g/K7M4QX/{self.pokojnik.pk}/prijavi/?poruka={self.poruka.pk}"')

    def test_predlozak_linka_za_medij(self):
        from django.template.loader import render_to_string

        html = render_to_string(
            "javno/_prijavi_link.html", {"kod": "K7M4QX", "pokojnik": self.pokojnik, "medij": self.slika}
        )
        self.assertIn(f'/g/K7M4QX/{self.pokojnik.pk}/prijavi/?medij={self.slika.pk}"', html)

    def test_vlasnik_ne_vidi_tko_je_prijavio(self):
        self.prijavi(f"?poruka={self.poruka.pk}", email_prijavitelja="tajni.prijavitelj@example.com")
        self.client.force_login(self.ana)
        for adresa in ("/vlasnik/", "/vlasnik/K7M4QX/", "/vlasnik/K7M4QX/knjiga/", f"/g/K7M4QX/{self.pokojnik.pk}/"):
            with self.subTest(adresa=adresa):
                odgovor = self.client.get(adresa)
                self.assertEqual(odgovor.status_code, 200)
                self.assertNotContains(odgovor, "tajni.prijavitelj")
                self.assertNotContains(odgovor, "To sam ja.")


class AdminPrijavaTest(KnjigaBaza):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.admin = Korisnik.objects.create(
            username="admin", email="admin@example.com", is_staff=True, is_superuser=True
        )
        cls.slika = Medij.objects.create(pokojnik=cls.pokojnik, vrsta="slika", status="gotov", datoteka="grobovi/t/slika.webp", slicica="grobovi/t/slicica.webp")
        cls.poruka = PorukaSjecanja.objects.create(
            pokojnik=cls.pokojnik, ime_autora="Ivka", tekst="Ružna poruka", status="odobrena"
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def nova(self, razlog=Razlog.UVREDLJIV, prije_dana=0, **polja):
        prijava = PrijavaSadrzaja.objects.create(pokojnik=self.pokojnik, razlog=razlog, **polja)
        if prije_dana:
            PrijavaSadrzaja.objects.filter(pk=prijava.pk).update(
                stvoreno=timezone.now() - timedelta(days=prije_dana)
            )
        return prijava

    def akcija(self, naziv, *prijave):
        return self.client.post(
            "/admin/knjiga/prijavasadrzaja/",
            {"action": naziv, "_selected_action": [p.pk for p in prijave]},
        )

    def test_sakrij_sliku_i_poruku(self):
        Pokojnik.objects.filter(pk=self.pokojnik.pk).update(profilna_slika=self.slika)
        za_sliku = self.nova(Razlog.NA_SLICI_SAM, medij=self.slika)
        za_poruku = self.nova(poruka=self.poruka)
        za_profil = self.nova()
        self.akcija("sakrij_sadrzaj", za_sliku, za_poruku, za_profil)
        self.slika.refresh_from_db()
        self.poruka.refresh_from_db()
        self.assertTrue(self.slika.skriven)
        self.assertTrue(self.poruka.skrivena)
        self.pokojnik.refresh_from_db()
        self.assertIsNone(self.pokojnik.profilna_slika)
        za_sliku.refresh_from_db()
        self.assertEqual(za_sliku.status, PrijavaSadrzaja.Status.U_OBRADI)

        # Posjetitelj više ne vidi poruku, a vlasnik je ne može vratiti.
        uredjaj = self.posjetitelj()
        self.assertNotContains(self.profil(uredjaj), "Ružna poruka")
        self.assertEqual(
            uredjaj.get(f"/g/K7M4QX/{self.pokojnik.pk}/prijavi/?medij={self.slika.pk}").status_code, 404
        )
        vlasnik = self.client_class()
        vlasnik.force_login(self.ana)
        self.assertEqual(vlasnik.post(f"/vlasnik/K7M4QX/knjiga/{self.poruka.pk}/odobri/").status_code, 404)

    def test_oznaci_rijeseno(self):
        prijava = self.nova()
        self.akcija("oznaci_rijeseno", prijava)
        prijava.refresh_from_db()
        self.assertEqual(prijava.status, PrijavaSadrzaja.Status.RIJESENA)
        self.assertIsNotNone(prijava.rijeseno_u)

    def test_filtar_prekoracen_rok(self):
        stara = self.nova(prije_dana=8)
        self.nova(prije_dana=8, status=PrijavaSadrzaja.Status.RIJESENA)
        self.nova(prije_dana=6)
        odgovor = self.client.get("/admin/knjiga/prijavasadrzaja/?rok=prekoracen")
        self.assertEqual(list(odgovor.context["cl"].result_list), [stara])

    def test_osobni_zahtjevi_su_prvi(self):
        starija = self.nova(Razlog.UVREDLJIV, prije_dana=2)
        osobni = self.nova(Razlog.NA_SLICI_SAM, prije_dana=3)
        novija = self.nova(Razlog.DRUGO)
        odgovor = self.client.get("/admin/knjiga/prijavasadrzaja/")
        self.assertEqual(list(odgovor.context["cl"].result_list), [osobni, novija, starija])

    def test_admin_stranice_rade(self):
        prijava = self.nova(medij=self.slika)
        self.assertEqual(self.client.get("/admin/knjiga/prijavasadrzaja/").status_code, 200)
        self.assertEqual(self.client.get(f"/admin/knjiga/prijavasadrzaja/{prijava.pk}/change/").status_code, 200)
        self.assertIn(site._registry[PrijavaSadrzaja].__class__.__name__, "PrijavaSadrzajaAdmin")
