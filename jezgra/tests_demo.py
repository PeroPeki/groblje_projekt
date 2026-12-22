"""Testovi naredbe napuni_demo (P-40).

Slike se obrađuju stvarno (ista obrada kao upload), a ffmpeg se lažira, osim u
jednom testu, da testovi ostanu brzi.
"""

import csv
import json
import re
import shutil
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from jezgra import demo
from jezgra.models import Grob, Partner, Plocica, Pokojnik, SerijaPlocica, Srodnik
from knjiga.models import PorukaSjecanja
from korisnici.models import Korisnik
from mediji.models import Medij
from partneri.izvjestaji import aktivirane_plocice, prosli_mjesec

MAPA_DEMO = Path(settings.BASE_DIR) / "demo"


def lazni_video(medij, izvor, mapa):
    """Zamjena za ffmpeg: mala „obrađena” datoteka i poster iz prave obrade slike."""
    from mediji.obrada import obradi_sliku

    izlaz = mapa / "video.mp4"
    izlaz.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64)
    poster, _m, _s, _v = obradi_sliku(MAPA_DEMO / "slike" / "more_i_sunce.jpg")
    return {
        "datoteka": ("video.mp4", izlaz),
        "slicica": ("kadar.webp", poster),
        "polja": {"sirina": 854, "visina": 480, "trajanje_sekundi": 6, "velicina_bajtova": 100},
    }


class NapuniDemoBaza(TestCase):
    def setUp(self):
        super().setUp()
        self.mapa = Path(tempfile.mkdtemp(prefix="demo-test-"))
        self.addCleanup(shutil.rmtree, self.mapa, ignore_errors=True)
        postavke = override_settings(DEBUG=True, MEDIA_ROOT=str(self.mapa / "media"))
        postavke.enable()
        self.addCleanup(postavke.disable)
        self.csv = self.mapa / "demo_pristup.csv"

    def pokreni(self, *argumenti, pravi_ffmpeg=False):
        izlaz = StringIO()
        if pravi_ffmpeg:
            call_command("napuni_demo", *argumenti, csv=str(self.csv), stdout=izlaz)
        else:
            with mock.patch("mediji.video.obradi_video_medija", side_effect=lazni_video):
                call_command("napuni_demo", *argumenti, csv=str(self.csv), stdout=izlaz)
        return izlaz.getvalue()

    def retci_csv(self):
        with open(self.csv, encoding="utf-8") as datoteka:
            return list(csv.DictReader(datoteka))

    def stanje(self):
        return {
            model.__name__: model.objects.count()
            for model in (Partner, SerijaPlocica, Plocica, Grob, Pokojnik, Srodnik, Medij, PorukaSjecanja, Korisnik)
        }


class NapuniDemoTest(NapuniDemoBaza):
    def test_na_praznoj_bazi_stvara_demo_iz_plana(self):
        ispis = self.pokreni()

        partner = Partner.objects.get()
        self.assertEqual(partner.naziv, "Gradsko groblje Primjerovo (demo)")
        self.assertEqual(str(partner.postotak_provizije), "25.00")
        self.assertEqual(partner.napomena, demo.OZNAKA_DEMO)
        serija = SerijaPlocica.objects.get(oznaka="DEMO-01")
        self.assertEqual(serija.plocice.count(), 10)
        self.assertEqual(serija.plocice.filter(status=Plocica.Status.NEAKTIVIRANA).count(), 5)
        self.assertEqual(aktivirane_plocice(partner, *prosli_mjesec()).count(), 3)

        kovacic = Grob.objects.get(naziv="Obitelj Kovačić")
        self.assertEqual(kovacic.pokojnici.count(), 3)
        self.assertEqual(Medij.objects.filter(pokojnik__grob=kovacic, vrsta=Medij.Vrsta.VIDEO).count(), 1)
        self.assertEqual(
            Pokojnik.objects.filter(grob=kovacic, mediji__vrsta=Medij.Vrsta.VIDEO).distinct().count(), 1
        )
        srodnici = Srodnik.objects.filter(pokojnik__grob=kovacic)
        self.assertTrue(srodnici.filter(povezani_pokojnik__isnull=False).exists())
        self.assertTrue(srodnici.filter(povezani_pokojnik__isnull=True, pristanak_na_prikaz=True).exists())
        poruke = PorukaSjecanja.objects.filter(pokojnik__grob=kovacic)
        self.assertEqual(poruke.filter(status=PorukaSjecanja.Status.ODOBRENA).count(), 5)
        self.assertEqual(poruke.filter(status=PorukaSjecanja.Status.NA_CEKANJU).count(), 2)
        self.assertEqual(Grob.objects.get(naziv="Obitelj Marinović").pokojnici.count(), 1)

        # Mediji su prošli pravu obradu: gotovi, s datotekama, prva slika je profilna.
        self.assertFalse(Medij.objects.exclude(status=Medij.Status.GOTOV).exists())
        for medij in Medij.objects.all():
            self.assertTrue((self.mapa / "media" / medij.datoteka.name).exists())
            self.assertFalse((self.mapa / "media" / medij.kljuc_izvornika).exists())  # izvornik je obrisan
        ana = kovacic.pokojnici.get(ime="Ana")
        self.assertEqual(ana.profilna_slika.vrsta, Medij.Vrsta.SLIKA)
        self.assertTrue(ana.profilna_slika.slicica.name.endswith(".webp"))

        partnerov = Korisnik.objects.get(email="partner.demo@example.com")
        self.assertEqual(partnerov.partner, partner)
        self.assertEqual(kovacic.kontakt_za_prijavu.email, "vlasnik.demo@example.com")
        self.assertFalse(Korisnik.objects.exclude(email__endswith="@example.com").exists())
        self.assertFalse(Korisnik.objects.filter(is_staff=True).exists())

        # Ispis i CSV imaju svaku pločicu.
        for plocica in Plocica.objects.all():
            self.assertIn(plocica.kod, ispis)
        retci = self.retci_csv()
        self.assertEqual(sum(r["vrsta"] == "grob" for r in retci), 5)
        self.assertEqual(sum(r["vrsta"] == "neaktivirana" for r in retci), 5)

    def test_ispisana_lozinka_i_aktivacijski_kodovi_vrijede_a_u_bazi_su_samo_hashevi(self):
        self.pokreni()
        retci = self.retci_csv()
        lozinka = next(r["lozinka"] for r in retci if r["vrsta"] == "grob")
        for grob in Grob.objects.all():
            self.assertTrue(grob.provjeri_lozinku(lozinka))
            self.assertNotIn(lozinka, grob.lozinka_hash)
        for redak in (r for r in retci if r["vrsta"] == "neaktivirana"):
            plocica = Plocica.objects.get(kod=redak["kod"])
            self.assertRegex(redak["aktivacijski_kod"], r"^[2-9A-Z]{8}$")
            self.assertTrue(plocica.provjeri_aktivacijski_kod(redak["aktivacijski_kod"]))
            self.assertNotIn(redak["aktivacijski_kod"], plocica.aktivacijski_kod_hash)

    def test_posjetitelj_vidi_demo_grob_i_izravan_profil(self):
        self.pokreni()
        lozinka = next(r["lozinka"] for r in self.retci_csv() if r["vrsta"] == "grob")
        kovacic = Grob.objects.get(naziv="Obitelj Kovačić")
        kod = kovacic.plocica.kod
        self.client.post(f"/g/{kod}/", {"lozinka": lozinka})
        popis = self.client.get(f"/g/{kod}/")
        self.assertContains(popis, "Ana Kovačić")
        self.assertContains(popis, "Katarina Kovačić")
        ana = kovacic.pokojnici.get(ime="Ana")
        profil = self.client.get(f"/g/{kod}/{ana.pk}/")
        self.assertContains(profil, "Tomislav Kovačić")  # živuća osoba s pristankom
        self.assertNotContains(profil, "Ivana Kovačić")  # bez pristanka se ne prikazuje
        self.assertNotContains(profil, kovacic.oznaka_grobnog_mjesta)
        self.assertContains(profil, "<video")
        self.assertNotContains(profil, "Lijepa stranica.")  # poruka na čekanju

        marinovic = Grob.objects.get(naziv="Obitelj Marinović")
        drugi = marinovic.plocica.kod
        self.client.post(f"/g/{drugi}/", {"lozinka": lozinka})
        odgovor = self.client.get(f"/g/{drugi}/")
        self.assertRedirects(odgovor, f"/g/{drugi}/{marinovic.pokojnici.get().pk}/")

    def test_zadana_lozinka(self):
        self.pokreni("--lozinka", "spomen-demo")
        self.assertTrue(Grob.objects.get(naziv="Obitelj Kovačić").provjeri_lozinku("spomen-demo"))
        with self.assertRaisesMessage(CommandError, "najmanje 6"):
            self.pokreni("--lozinka", "kratk")

    def test_pravi_ffmpeg(self):
        if shutil.which(settings.FFMPEG) is None:
            self.skipTest("ffmpeg nije instaliran")
        self.pokreni(pravi_ffmpeg=True)
        video = Medij.objects.get(vrsta=Medij.Vrsta.VIDEO)
        self.assertEqual(video.status, Medij.Status.GOTOV)
        self.assertEqual(video.trajanje_sekundi, 6)
        self.assertTrue(video.datoteka.name.endswith(".mp4"))


class NezapisivaMapaTest(NapuniDemoBaza):
    def test_nezapisiva_mapa_za_csv_ne_rusi_naredbu(self):
        # U Docker slici mapa aplikacije nije zapisiva: demo se stvori, tablica ostane ispisana.
        self.csv = self.mapa / "zakljucano" / "demo_pristup.csv"
        self.csv.parent.mkdir()
        self.csv.parent.chmod(0o500)
        self.addCleanup(self.csv.parent.chmod, 0o700)
        izlaz = self.pokreni()
        self.assertIn("Demo je spreman", izlaz)
        self.assertIn("Obitelj Kovačić", izlaz)
        self.assertFalse(self.csv.exists())
        self.assertTrue(Grob.objects.filter(naziv="Obitelj Kovačić").exists())


class PonovnoPokretanjeTest(NapuniDemoBaza):
    def test_ponovno_pokretanje_ne_stvara_duplikate_i_cuva_kodove(self):
        self.pokreni()
        prije = self.stanje()
        kodovi = {g.naziv: g.plocica.kod for g in Grob.objects.select_related("plocica")}
        neaktivirane = set(Plocica.objects.filter(status=Plocica.Status.NEAKTIVIRANA).values_list("kod", flat=True))
        stare_datoteke = {m.datoteka.name for m in Medij.objects.all()}

        with self.captureOnCommitCallbacks(execute=True):  # signal briše stare datoteke nakon commita
            self.pokreni()

        self.assertEqual(self.stanje(), prije)
        self.assertEqual({g.naziv: g.plocica.kod for g in Grob.objects.select_related("plocica")}, kodovi)
        self.assertEqual(
            set(Plocica.objects.filter(status=Plocica.Status.NEAKTIVIRANA).values_list("kod", flat=True)), neaktivirane
        )
        for ime in stare_datoteke:
            self.assertFalse((self.mapa / "media" / ime).exists(), ime)

    def test_ne_dira_podatke_koji_nisu_demo(self):
        pravi = Partner.objects.create(naziv="Pravi partner")
        serija = SerijaPlocica.objects.create(partner=pravi, oznaka="PRAVA-01", broj_komada=1)
        korisnik = Korisnik.objects.create(username="netko", email="netko@example.com")
        plocica = Plocica.objects.create(serija=serija, kod="PRAV23", aktivacijski_kod_hash="!", status="aktivirana")
        grob = Grob(plocica=plocica, partner=pravi, naziv="Obitelj Prava", vlasnik_ime="X", kontakt_za_prijavu=korisnik)
        grob.postavi_lozinku("lozinka-prava")
        grob.save()

        self.pokreni()
        self.pokreni()
        self.assertTrue(Grob.objects.filter(pk=grob.pk).exists())
        self.assertTrue(Partner.objects.filter(pk=pravi.pk).exists())
        self.assertEqual(Partner.objects.count(), 2)

    def test_tuda_serija_demo_01_zaustavlja_naredbu_prije_promjena(self):
        pravi = Partner.objects.create(naziv="Pravi partner")
        SerijaPlocica.objects.create(partner=pravi, oznaka="DEMO-01", broj_komada=1)
        with self.assertRaisesMessage(CommandError, "ne pripada demo partneru"):
            self.pokreni()
        self.assertEqual(Partner.objects.count(), 1)

    def test_administratorski_racun_s_demo_adresom_zaustavlja_naredbu(self):
        Korisnik.objects.create(username="a", email="vlasnik.demo@example.com", is_staff=True)
        with self.assertRaisesMessage(CommandError, "administratorski"):
            self.pokreni()
        self.assertFalse(Partner.objects.exists())


class ZastitaProdukcijeTest(NapuniDemoBaza):
    def test_uz_debug_false_odbija_rad_bez_zastavice(self):
        with override_settings(DEBUG=False):
            with self.assertRaisesMessage(CommandError, "--da-sigurno"):
                self.pokreni()
        self.assertFalse(Partner.objects.exists())
        self.assertFalse(self.csv.exists())

    def test_uz_zastavicu_radi_i_uz_debug_false(self):
        with override_settings(DEBUG=False):
            self.pokreni("--da-sigurno")
        self.assertEqual(Plocica.objects.count(), 10)


class DemoDatotekeTest(TestCase):
    def test_svaka_datoteka_u_demo_ima_zapis_u_izvorima(self):
        izvori = (MAPA_DEMO / "IZVORI.md").read_text(encoding="utf-8")
        preskoci = {"IZVORI.md", "demo_pristup.csv"}
        datoteke = [
            p.relative_to(MAPA_DEMO).as_posix()
            for p in MAPA_DEMO.rglob("*")
            if p.is_file() and p.name not in preskoci and "__pycache__" not in p.parts and p.name != ".DS_Store"
        ]
        self.assertGreater(len(datoteke), 3)
        for datoteka in datoteke:
            self.assertIn(f"`{datoteka}`", izvori, datoteka)

    def test_sadrzaj_koristi_samo_izmisljene_adrese_i_postojece_datoteke(self):
        sadrzaj = json.loads((MAPA_DEMO / "sadrzaj.json").read_text(encoding="utf-8"))
        tekst = json.dumps(sadrzaj, ensure_ascii=False)
        for email in re.findall(r"[\w.+-]+@[\w.-]+", tekst):
            self.assertTrue(email.endswith("@example.com"), email)
        self.assertIn("(demo)", sadrzaj["partner"]["naziv"])
        for grob in sadrzaj["grobovi"]:
            for pokojnik in grob["pokojnici"]:
                for medij in pokojnik["slike"] + pokojnik["videi"]:
                    self.assertTrue((MAPA_DEMO / medij["datoteka"]).is_file(), medij["datoteka"])

    def test_csv_s_pristupom_nije_u_gitu(self):
        gitignore = (Path(settings.BASE_DIR) / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("demo/demo_pristup.csv", gitignore.splitlines())
