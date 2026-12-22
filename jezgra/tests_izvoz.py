"""P-36: izvoz groba u ZIP, potpisani link i brisanje starih izvoza."""

import io
import json
import os
import re
import tempfile
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from django_q.models import Schedule

from jezgra import izvoz as izvoz_modul
from jezgra.models import IzvozGroba, Pokojnik, Srodnik
from knjiga.models import PorukaSjecanja, PrijavaSadrzaja
from korisnici.models import Korisnik
from mediji.models import Medij
from mediji.tests.pomocno import PrivremeniMediji, napravi_grob
from mediji.tests.test_pohrana import LAZNI_R2
from pristup.models import ZahtjevZaPristup

ZLONAMJERNO = '<script>alert("x")</script><img src="https://primjer.invalid/a.png">'


class IzvozBaza(PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.grob, self.ivana, self.ana = napravi_grob("IZV234", "ana@example.com", naziv="Obitelj Izvozić")
        self.grob.napomena = "Tajna napomena administratora"
        self.grob.save()
        self.ivana.biografija = f"Prvi red.\n\nDrugi red {ZLONAMJERNO}"
        self.ivana.datum_rodjenja = date(1940, 5, 3)
        self.ivana.save()
        self.josip = Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Izvozić")

        self.slika = self.medij(self.ivana, "slika.webp", opis=f"More {ZLONAMJERNO}")
        self.ivana.profilna_slika = self.slika
        self.ivana.save()
        self.video = self.medij(self.josip, "video.mp4", vrsta=Medij.Vrsta.VIDEO, trajanje_sekundi=12)
        self.skrivena = self.medij(self.ivana, "skrivena.webp", skriven=True)
        self.u_obradi = self.medij(self.ivana, "obrada.webp", status=Medij.Status.U_OBRADI)

        Srodnik.objects.create(pokojnik=self.ivana, vrsta_srodstva="suprug", povezani_pokojnik=self.josip)
        Srodnik.objects.create(
            pokojnik=self.ivana, vrsta_srodstva="kci", ime_i_prezime="Marta Pristalić", pristanak_na_prikaz=True
        )
        Srodnik.objects.create(pokojnik=self.ivana, vrsta_srodstva="sin", ime_i_prezime="Tajni Sinić")

        poruka = {"pokojnik": self.ivana, "status": PorukaSjecanja.Status.ODOBRENA}
        self.odobrena = PorukaSjecanja.objects.create(ime_autora="Susjeda Kata", tekst=f"Počivaj u miru {ZLONAMJERNO}", **poruka)
        PorukaSjecanja.objects.create(ime_autora="Skriveni", tekst="Sakrili smo je", skrivena=True, **poruka)
        PorukaSjecanja.objects.create(pokojnik=self.ivana, ime_autora="Čeka", tekst="Na čekanju")
        PorukaSjecanja.objects.create(
            pokojnik=self.ivana, ime_autora="Odbijen", tekst="Odbijena", status=PorukaSjecanja.Status.ODBIJENA
        )
        PrijavaSadrzaja.objects.create(
            pokojnik=self.ivana, razlog="drugo", email_prijavitelja="prijavitelj@example.com"
        )
        ZahtjevZaPristup.objects.create(grob=self.grob, ime="Posjetitelj", email="posjetitelj@example.com")

    def medij(self, pokojnik, naziv, vrsta=Medij.Vrsta.SLIKA, status=Medij.Status.GOTOV, **polja):
        ime = default_storage.save(f"grobovi/{self.grob.pk}/{naziv}", ContentFile(f"sadrzaj {naziv}".encode()))
        medij = Medij.objects.create(pokojnik=pokojnik, vrsta=vrsta, status=status, **polja)
        medij.datoteka.name = ime
        medij.save()
        return medij

    def zip(self, grob=None) -> zipfile.ZipFile:
        izlaz = io.BytesIO()
        izvoz_modul.napravi_zip(grob or self.grob, izlaz)
        return zipfile.ZipFile(io.BytesIO(izlaz.getvalue()))


class SadrzajZipaTest(IzvozBaza):
    def test_datoteke_u_zipu(self):
        arhiva = self.zip()
        self.assertIsNone(arhiva.testzip())
        self.assertEqual(
            sorted(arhiva.namelist()),
            ["index.html", "mediji/slika.webp", "mediji/video.mp4", "podaci.json"],
        )
        self.assertEqual(arhiva.read("mediji/slika.webp"), b"sadrzaj slika.webp")

    def test_podaci_json(self):
        podaci = json.loads(self.zip().read("podaci.json"))
        self.assertEqual(
            podaci["grob"],
            {
                "kod": "IZV234",
                "naziv": "Obitelj Izvozić",
                "vlasnik": "Stjepan Medić",
                "partner": "Gradsko groblje Primjerovo",
                "aktivirano": None,
            },
        )
        ivana, josip = podaci["pokojnici"]
        self.assertEqual((ivana["ime"], ivana["datum_rodjenja"]), ("Ivana", "1940-05-03"))
        self.assertEqual(ivana["profilna_slika"], "mediji/slika.webp")
        self.assertEqual([m["datoteka"] for m in ivana["slike"]], ["mediji/slika.webp"])
        self.assertEqual(josip["videi"][0]["trajanje_sekundi"], 12)
        self.assertEqual(
            ivana["srodnici"],
            [
                {"srodstvo": "suprug", "ime": "Josip Izvozić", "oznaka": "pokojnik-2"},
                {"srodstvo": "kći", "ime": "Marta Pristalić", "oznaka": None},
            ],
        )
        self.assertEqual([p["ime_autora"] for p in ivana["poruke"]], ["Susjeda Kata"])
        self.assertEqual(set(ivana["poruke"][0]), {"ime_autora", "tekst", "stvoreno"})

    def test_nema_hasha_oznake_emailova_ni_skrivenog_sadrzaja(self):
        arhiva = self.zip()
        sve = b"".join(arhiva.read(ime) for ime in arhiva.namelist()).decode()
        for tajna in (
            self.grob.lozinka_hash,
            "lozinka",
            self.grob.oznaka_grobnog_mjesta,
            "Polje X",
            "@example.com",
            "Tajna napomena",
            "Tajni Sinić",  # živući srodnik bez pristanka
            "Sakrili smo je",
            "Na čekanju",
            "Odbijena",
            "skrivena.webp",
            "obrada.webp",
            "Posjetitelj",
        ):
            with self.subTest(tajna=tajna):
                self.assertNotIn(tajna, sve)

    def test_index_html_radi_bez_interneta_i_sve_je_escapeano(self):
        html = self.zip().read("index.html").decode()
        self.assertIn("Ivana Medić", html)
        self.assertIn("Josip Izvozić", html)
        self.assertIn('src="mediji/slika.webp"', html)
        self.assertIn('src="mediji/video.mp4"', html)
        self.assertIn('href="#pokojnik-2"', html)
        self.assertIn("Susjeda Kata", html)
        self.assertIn("3. svibnja 1940.", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script", html)
        # Svi src i href su relativni: u mapu mediji/ ili na sidro u stranici.
        for poveznica in re.findall(r'(?:src|href)="([^"]*)"', html):
            with self.subTest(poveznica=poveznica):
                self.assertRegex(poveznica, r"^(mediji/[0-9a-z._-]+|#pokojnik-\d+)$")
        self.assertNotIn("<link", html)

    def test_datoteka_koje_nema_u_pohrani_se_preskace(self):
        default_storage.delete(self.video.datoteka.name)
        with self.assertLogs("jezgra.izvoz", "WARNING"):
            arhiva = self.zip()
        self.assertNotIn("mediji/video.mp4", arhiva.namelist())
        self.assertEqual(json.loads(arhiva.read("podaci.json"))["pokojnici"][1]["videi"], [])


class NaredbaTest(IzvozBaza):
    def setUp(self):
        super().setUp()
        self.mapa = Path(tempfile.mkdtemp(prefix="izvoz-test-"))

    def tearDown(self):
        for datoteka in self.mapa.iterdir():
            datoteka.unlink()
        self.mapa.rmdir()
        super().tearDown()

    def test_naredba_sprema_zip(self):
        putanja = self.mapa / "grob.zip"
        izlaz = io.StringIO()
        call_command("izvezi_grob", "izv234", izlaz=str(putanja), stdout=izlaz)
        self.assertIn("IZV234", izlaz.getvalue())
        with zipfile.ZipFile(putanja) as arhiva:
            self.assertIn("index.html", arhiva.namelist())
        self.assertEqual(list(self.mapa.iterdir()), [putanja])  # bez privremenih datoteka

    def test_nepostojeci_kod_i_postojeca_datoteka(self):
        with self.assertRaisesMessage(CommandError, "ne postoji"):
            call_command("izvezi_grob", "ZZZ999", izlaz=str(self.mapa / "a.zip"))
        postojeca = self.mapa / "b.zip"
        postojeca.write_bytes(b"staro")
        with self.assertRaisesMessage(CommandError, "već postoji"):
            call_command("izvezi_grob", "IZV234", izlaz=str(postojeca))
        self.assertEqual(postojeca.read_bytes(), b"staro")
        call_command("izvezi_grob", "IZV234", izlaz=str(postojeca), prepisi=True, stdout=io.StringIO())
        self.assertTrue(zipfile.is_zipfile(postojeca))


class AdminIzvozTest(IzvozBaza):
    def setUp(self):
        super().setUp()
        self.admin = Korisnik.objects.create(
            username="admin", email="admin@example.com", is_staff=True, is_superuser=True
        )
        self.client.force_login(self.admin)

    def pokreni(self):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                "/admin/jezgra/grob/",
                {"action": "izvezi_zip", "_selected_action": [self.grob.pk]},
                follow=True,
            )

    def test_akcija_pokrece_pozadinski_zadatak(self):
        with mock.patch("jezgra.admin.async_task") as zadatak:
            self.pokreni()
        izvoz = IzvozGroba.objects.get()
        zadatak.assert_called_once_with("jezgra.zadaci.izvezi", izvoz.pk)
        self.assertEqual(izvoz.status, IzvozGroba.Status.U_IZRADI)
        self.assertEqual(izvoz.zatrazio, self.admin)

    @override_settings(DEBUG=True)
    def test_od_akcije_do_preuzimanja(self):
        odgovor = self.pokreni()
        self.assertContains(odgovor, "Izvoz je pokrenut za 1 grob.")
        izvoz = IzvozGroba.objects.get()
        self.assertEqual(izvoz.status, IzvozGroba.Status.GOTOV)  # u testovima zadatak radi odmah
        self.assertRegex(izvoz.datoteka, r"^izvozi/IZV234-\d{8}-\d{4}-[0-9a-f]{16}\.zip$")
        self.assertTrue(default_storage.exists(izvoz.datoteka))
        self.assertEqual(izvoz.velicina_bajtova, default_storage.size(izvoz.datoteka))

        popis = self.client.get("/admin/jezgra/izvozgroba/")
        link = re.search(r'href="(/izvozi/[^"]+)">Preuzmi ZIP', popis.content.decode()).group(1)
        self.assertNotIn("IZV234", link)  # ključ se ne vidi u linku, samo potpis
        preuzeto = self.client.get(link)
        self.assertEqual(preuzeto.status_code, 200)
        self.assertIn("attachment", preuzeto["Content-Disposition"])
        with zipfile.ZipFile(io.BytesIO(b"".join(preuzeto.streaming_content))) as arhiva:
            self.assertIn("podaci.json", arhiva.namelist())

    def test_greska_u_izvozu_ne_rusi_zadatak(self):
        with mock.patch("jezgra.izvoz.napravi_zip", side_effect=OSError("disk")):
            with self.assertLogs("jezgra.izvoz", "ERROR"):
                self.pokreni()
        izvoz = IzvozGroba.objects.get()
        self.assertEqual(izvoz.status, IzvozGroba.Status.GRESKA)
        self.assertEqual(izvoz.datoteka, "")

    def test_samo_superuser_izvozi_i_vidi_izvoze(self):
        osoblje = Korisnik.objects.create(username="osoblje", email="osoblje@example.com", is_staff=True)
        from django.contrib.auth.models import Permission

        osoblje.user_permissions.set(Permission.objects.filter(codename__in=["view_grob", "view_izvozgroba"]))
        self.client.force_login(osoblje)
        odgovor = self.client.get("/admin/jezgra/grob/")
        self.assertEqual(odgovor.status_code, 200)
        self.assertNotContains(odgovor, "izvezi_zip")
        self.assertEqual(self.client.get("/admin/jezgra/izvozgroba/").status_code, 403)

    def test_brisanje_izvoza_u_adminu_brise_datoteku(self):
        self.pokreni()
        izvoz = IzvozGroba.objects.get()
        self.client.post(f"/admin/jezgra/izvozgroba/{izvoz.pk}/delete/", {"post": "yes"})
        self.assertFalse(IzvozGroba.objects.exists())
        self.assertFalse(default_storage.exists(izvoz.datoteka))


class PotpisaniLinkTest(PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.ime = default_storage.save("izvozi/AB2CD3-proba.zip", ContentFile(b"PK zip"))

    @override_settings(DEBUG=True)
    def test_link_vrijedi_24_sata(self):
        sada = time.time()
        with mock.patch("django.core.signing.time.time", return_value=sada - 23 * 3600):
            url = izvoz_modul.potpisani_link(self.ime)
        self.assertEqual(self.client.get(url).status_code, 200)
        with mock.patch("django.core.signing.time.time", return_value=sada - 24 * 3600 - 1):
            url = izvoz_modul.potpisani_link(self.ime)
        self.assertEqual(self.client.get(url).status_code, 404)

    @override_settings(DEBUG=True)
    def test_promijenjen_potpis_i_tudja_datoteka_ne_rade(self):
        url = izvoz_modul.potpisani_link(self.ime)
        self.assertEqual(self.client.get(url[:-3] + "xx/").status_code, 404)
        # Potpis za medij (druga sol) ne otvara izvoz, a potpis izvoza ne otvara medij.
        medij = default_storage.save("grobovi/1/a.webp", ContentFile(b"RIFF"))
        self.assertEqual(self.client.get(default_storage.url(medij).replace("/mediji/datoteka/", "/izvozi/")).status_code, 404)
        self.assertEqual(self.client.get(url.replace("/izvozi/", "/mediji/datoteka/")).status_code, 404)
        # Ni naš potpis ne otvara datoteku izvan izvozi/.
        lazni = izvoz_modul.potpisani_link("grobovi/1/a.webp")
        self.assertEqual(self.client.get(lazni).status_code, 404)

    def test_bez_debuga_lokalno_preuzimanje_ne_postoji(self):
        self.assertEqual(self.client.get(izvoz_modul.potpisani_link(self.ime)).status_code, 404)

    @override_settings(**LAZNI_R2)
    def test_uz_r2_link_potpisuje_r2_na_24_sata(self):
        with mock.patch("mediji.pohrana.r2_klijent") as klijent:
            klijent.return_value.generate_presigned_url.return_value = "https://r2.example/potpisano"
            self.assertEqual(izvoz_modul.potpisani_link(self.ime), "https://r2.example/potpisano")
        klijent.return_value.generate_presigned_url.assert_called_once_with(
            "get_object",
            Params={
                "Bucket": "vjecnaspomen-test",
                "Key": self.ime,
                "ResponseContentDisposition": 'attachment; filename="AB2CD3-proba.zip"',
            },
            ExpiresIn=24 * 3600,
        )


class BrisanjeStarihTest(PrivremeniMediji, TestCase):
    def test_raspored_iz_migracije(self):
        raspored = Schedule.objects.get(func="jezgra.zadaci.obrisi_stare_izvoze")
        self.assertEqual(raspored.schedule_type, Schedule.DAILY)
        self.assertEqual(raspored.repeats, -1)

    def test_brisu_se_izvozi_stariji_od_7_dana(self):
        grob, _, _ = napravi_grob("IZV235", "ana@example.com")
        stari_ime = default_storage.save("izvozi/IZV235-stari.zip", ContentFile(b"stari"))
        novi_ime = default_storage.save("izvozi/IZV235-novi.zip", ContentFile(b"novi"))
        sirocad = default_storage.save("izvozi/IZV999-bez-zapisa.zip", ContentFile(b"bez zapisa"))
        svjeza_sirocad = default_storage.save("izvozi/IZV998-svjez.zip", ContentFile(b"svjez"))
        osam_dana = time.time() - 8 * 24 * 3600
        os.utime(self.media_root / sirocad, (osam_dana, osam_dana))

        gotov = {"grob": grob, "status": IzvozGroba.Status.GOTOV}
        stari = IzvozGroba.objects.create(datoteka=stari_ime, **gotov)
        novi = IzvozGroba.objects.create(datoteka=novi_ime, **gotov)
        IzvozGroba.objects.filter(pk=stari.pk).update(stvoreno=timezone.now() - timedelta(days=7, minutes=1))

        from jezgra import zadaci

        self.assertEqual(zadaci.obrisi_stare_izvoze(), 2)
        self.assertEqual(list(IzvozGroba.objects.all()), [novi])
        self.assertFalse(default_storage.exists(stari_ime))
        self.assertFalse(default_storage.exists(sirocad))
        self.assertTrue(default_storage.exists(novi_ime))
        self.assertTrue(default_storage.exists(svjeza_sirocad))

    def test_bez_mape_izvoza_nema_greske(self):
        self.assertEqual(izvoz_modul.obrisi_stare(), 0)
