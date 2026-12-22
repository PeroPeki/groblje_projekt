"""P-29: slika postaje WebP do 2048 px, bez EXIF-a i GPS-a, uspravno."""

import io
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase
from django_q.tasks import async_task
from PIL import ExifTags, Image

from mediji.models import Medij
from mediji.obrada import obradi_medij

from .pomocno import DATOTEKE, PrivremeniMediji, napravi_grob


def jpeg(sirina, visina) -> bytes:
    izlaz = io.BytesIO()
    Image.new("RGB", (sirina, visina), (120, 120, 120)).save(izlaz, "JPEG", quality=50)
    return izlaz.getvalue()


class ObradaSlikeTest(PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.grob, self.pokojnik, _ = napravi_grob("MED267", "a@example.com")

    def poslana(self, sadrzaj: bytes) -> Medij:
        medij = Medij.objects.create(
            pokojnik=self.pokojnik,
            vrsta=Medij.Vrsta.SLIKA,
            status=Medij.Status.U_OBRADI,
            kljuc_izvornika=f"ulaz/{self.grob.pk}/{Medij.objects.count()}abc",
            velicina_bajtova=len(sadrzaj),
        )
        default_storage.save(medij.kljuc_izvornika, ContentFile(sadrzaj))
        return medij

    def otvori(self, polje) -> Image.Image:
        return Image.open(default_storage.open(polje.name, "rb"))

    def test_jpeg_s_gps_om_postaje_webp_bez_exifa_i_uspravan(self):
        medij = self.poslana((DATOTEKE / "gps.jpg").read_bytes())
        self.assertEqual(obradi_medij(medij.pk), "gotovo")
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GOTOV)
        self.assertRegex(medij.datoteka.name, rf"^grobovi/{self.grob.pk}/[0-9a-f]{{32}}\.webp$")
        self.assertRegex(medij.slicica.name, rf"^grobovi/{self.grob.pk}/[0-9a-f]{{32}}\.webp$")
        slika = self.otvori(medij.datoteka)
        self.assertEqual(slika.format, "WEBP")
        # Izvornik je 64 × 32 s oznakom „zakreni za 90°”: prikazuje se uspravno.
        self.assertEqual(slika.size, (32, 64))
        self.assertEqual((medij.sirina, medij.visina), (32, 64))
        self.assertEqual(len(slika.getexif()), 0)
        self.assertNotIn("exif", slika.info)
        self.assertNotIn("xmp", slika.info)
        sirovo = default_storage.open(medij.datoteka.name, "rb").read()
        self.assertNotIn(b"Exif", sirovo)
        self.assertNotIn(b"Mobitel Test", sirovo)
        self.assertEqual(len(self.otvori(medij.slicica).getexif()), 0)

    def test_izvornik_se_brise_nakon_uspjeha(self):
        medij = self.poslana((DATOTEKE / "gps.jpg").read_bytes())
        obradi_medij(medij.pk)
        self.assertFalse(default_storage.exists(medij.kljuc_izvornika))
        self.assertEqual(list((self.media_root / "ulaz" / str(self.grob.pk)).iterdir()), [])

    def test_heic_radi(self):
        medij = self.poslana((DATOTEKE / "mala.heic").read_bytes())
        self.assertEqual(obradi_medij(medij.pk), "gotovo")
        medij.refresh_from_db()
        slika = self.otvori(medij.datoteka)
        self.assertEqual(slika.format, "WEBP")
        self.assertEqual(slika.size, (48, 32))
        self.assertEqual(len(slika.getexif().get_ifd(ExifTags.IFD.GPSInfo)), 0)

    def test_velika_slika_se_smanjuje_na_2048_a_slicica_na_600(self):
        medij = self.poslana(jpeg(4000, 3000))
        obradi_medij(medij.pk)
        medij.refresh_from_db()
        self.assertEqual(self.otvori(medij.datoteka).size, (2048, 1536))
        self.assertEqual(self.otvori(medij.slicica).size, (600, 450))
        self.assertEqual(
            medij.velicina_bajtova,
            default_storage.size(medij.datoteka.name) + default_storage.size(medij.slicica.name),
        )

    def test_manja_slika_se_ne_povecava(self):
        medij = self.poslana(jpeg(800, 400))
        obradi_medij(medij.pk)
        medij.refresh_from_db()
        self.assertEqual(self.otvori(medij.datoteka).size, (800, 400))

    def test_ostecena_datoteka_daje_gresku_a_ne_rusi_worker(self):
        medij = self.poslana((DATOTEKE / "ostecena.jpg").read_bytes())
        self.assertEqual(obradi_medij(medij.pk), "greška")
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GRESKA)
        self.assertIn("nije moguće otvoriti", medij.poruka_greske)
        self.assertTrue(default_storage.exists(medij.kljuc_izvornika))  # za ponovni pokušaj

    def test_druga_vrsta_datoteke_s_nastavkom_slike_ne_prolazi(self):
        izlaz = io.BytesIO()
        Image.new("RGB", (10, 10)).save(izlaz, "BMP")
        medij = self.poslana(izlaz.getvalue())
        self.assertEqual(obradi_medij(medij.pk), "greška")

    def test_previse_piksela(self):
        with mock.patch("mediji.obrada.MAX_PIKSELA", 1000):
            medij = self.poslana(jpeg(100, 100))
            self.assertEqual(obradi_medij(medij.pk), "greška")
        medij.refresh_from_db()
        self.assertIn("prevelika", medij.poruka_greske)

    def test_neocekivana_greska_ne_rusi_worker(self):
        medij = self.poslana(jpeg(10, 10))
        with mock.patch("mediji.obrada.default_storage.open", side_effect=OSError("disk")):
            with self.assertLogs("mediji.obrada", "ERROR"):
                self.assertEqual(obradi_medij(medij.pk), "greška")
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GRESKA)

    def test_prva_gotova_slika_postaje_profilna(self):
        prva = self.poslana(jpeg(10, 10))
        druga = self.poslana(jpeg(10, 10))
        obradi_medij(prva.pk)
        obradi_medij(druga.pk)
        self.pokojnik.refresh_from_db()
        self.assertEqual(self.pokojnik.profilna_slika_id, prva.pk)

    def test_obrisan_medij_tijekom_obrade_ne_ozivljava(self):
        medij = self.poslana(jpeg(10, 10))

        def preuzmi_pa_obrisi(kljuc, odrediste):
            odrediste.write_bytes(jpeg(10, 10))
            Medij.objects.filter(pk=medij.pk).delete()  # vlasnik briše dok obrada traje

        with mock.patch("mediji.obrada._preuzmi", side_effect=preuzmi_pa_obrisi):
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(obradi_medij(medij.pk), "obrisan")
        self.assertFalse(Medij.objects.filter(pk=medij.pk).exists())
        self.assertEqual(list(self.media_root.glob("grobovi/**/*.webp")), [])

    def test_zadatak_kroz_red(self):
        medij = self.poslana(jpeg(10, 10))
        async_task("mediji.zadaci.obradi", medij.pk)  # u testovima sinkrono
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GOTOV)

    def test_vec_obradjen_se_preskace(self):
        medij = self.poslana(jpeg(10, 10))
        Medij.objects.filter(pk=medij.pk).update(status=Medij.Status.GOTOV)
        self.assertEqual(obradi_medij(medij.pk), "preskočeno")
