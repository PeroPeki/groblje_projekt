"""P-30: video postaje MP4 (H.264/AAC) do 1280 px, uz ograničenja trajanja.

Pravi ffmpeg nad malim datotekama (1–2 s), jedan po jedan.
"""

import json
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase

from mediji import video
from mediji.models import Medij
from mediji.obrada import obradi_medij

from .pomocno import DATOTEKE, PrivremeniMediji, napravi_grob


def ffprobe(putanja) -> dict:
    izlaz = subprocess.run(
        [settings.FFPROBE, "-v", "error", "-show_entries",
         "format=duration,format_name:format_tags:stream=codec_type,codec_name,width,height",
         "-of", "json", str(putanja)],
        capture_output=True, text=True, check=True, timeout=60,
    )
    return json.loads(izlaz.stdout)


class ObradaVideaTest(PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.grob, self.pokojnik, _ = napravi_grob("MED278", "a@example.com")

    def poslan(self, sadrzaj: bytes) -> Medij:
        medij = Medij.objects.create(
            pokojnik=self.pokojnik,
            vrsta=Medij.Vrsta.VIDEO,
            status=Medij.Status.U_OBRADI,
            kljuc_izvornika=f"ulaz/{self.grob.pk}/v{Medij.objects.count()}",
            velicina_bajtova=len(sadrzaj),
        )
        default_storage.save(medij.kljuc_izvornika, ContentFile(sadrzaj))
        return medij

    def test_mp4_postaje_h264_aac_bez_lokacije(self):
        medij = self.poslan((DATOTEKE / "test.mp4").read_bytes())
        mape = []
        stvarna = tempfile.TemporaryDirectory

        def zapamti(*args, **kwargs):
            mapa = stvarna(*args, **kwargs)
            mape.append(Path(mapa.name))
            return mapa

        with mock.patch("mediji.obrada.tempfile.TemporaryDirectory", side_effect=zapamti):
            self.assertEqual(obradi_medij(medij.pk), "gotovo")
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GOTOV)
        self.assertRegex(medij.datoteka.name, rf"^grobovi/{self.grob.pk}/[0-9a-f]{{32}}\.mp4$")
        self.assertRegex(medij.slicica.name, rf"^grobovi/{self.grob.pk}/[0-9a-f]{{32}}\.webp$")
        podaci = ffprobe(self.media_root / medij.datoteka.name)
        kodeci = {s["codec_type"]: s["codec_name"] for s in podaci["streams"]}
        self.assertEqual(kodeci, {"video": "h264", "audio": "aac"})
        self.assertNotIn("location", podaci["format"].get("tags", {}))
        self.assertEqual((medij.sirina, medij.visina), (640, 480))  # manji video se ne povećava
        self.assertEqual(medij.trajanje_sekundi, 2)
        self.assertFalse(default_storage.exists(medij.kljuc_izvornika))
        # Privremena mapa ne ostaje na disku.
        self.assertEqual(len(mape), 1)
        self.assertFalse(mape[0].exists())

    def test_velik_video_se_smanjuje_na_1280(self):
        medij = self.poslan((DATOTEKE / "veliki.mov").read_bytes())
        obradi_medij(medij.pk)
        medij.refresh_from_db()
        video_zapis = next(s for s in ffprobe(self.media_root / medij.datoteka.name)["streams"] if s["codec_type"] == "video")
        self.assertEqual((video_zapis["width"], video_zapis["height"]), (1280, 720))
        self.assertLessEqual(max(medij.sirina, medij.visina), 1280)

    def test_webm(self):
        medij = self.poslan((DATOTEKE / "test.webm").read_bytes())
        self.assertEqual(obradi_medij(medij.pk), "gotovo")

    def test_dulji_od_5_minuta_odbija_se(self):
        medij = self.poslan((DATOTEKE / "test.mp4").read_bytes())
        with mock.patch("mediji.video.podaci_videa", return_value={"trajanje": 300.5, "sirina": 1, "visina": 1}):
            self.assertEqual(obradi_medij(medij.pk), "greška")
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GRESKA)
        self.assertEqual(medij.poruka_greske, "Video je dulji od 5 minuta. Skratite ga i pošaljite ponovno.")
        self.assertFalse(default_storage.exists(medij.kljuc_izvornika))

    def test_grob_ne_smije_prijeci_20_minuta(self):
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="gotov", trajanje_sekundi=1199)
        medij = self.poslan((DATOTEKE / "test.mp4").read_bytes())
        self.assertEqual(obradi_medij(medij.pk), "greška")
        medij.refresh_from_db()
        self.assertIn("20 minuta", medij.poruka_greske)
        self.assertFalse(default_storage.exists(medij.kljuc_izvornika))

    def test_playlista_se_ne_salje_ffmpegu(self):
        playlista = b"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile:///etc/passwd\n#EXT-X-ENDLIST\n"
        medij = self.poslan(playlista)
        with mock.patch("mediji.video.subprocess.run") as pokretanje:
            self.assertEqual(obradi_medij(medij.pk), "greška")
        pokretanje.assert_not_called()
        medij.refresh_from_db()
        self.assertIn("nije video", medij.poruka_greske)

    def test_ostecen_video(self):
        sadrzaj = (DATOTEKE / "test.mp4").read_bytes()[:400]
        medij = self.poslan(sadrzaj)
        self.assertEqual(obradi_medij(medij.pk), "greška")
        medij.refresh_from_db()
        self.assertEqual(medij.status, Medij.Status.GRESKA)

    def test_ffmpeg_dobiva_listu_nase_putanje_i_timeout(self):
        medij = self.poslan((DATOTEKE / "test.mp4").read_bytes())
        pozivi = []
        stvarni = subprocess.run

        def zapisi(argumenti, **kwargs):
            pozivi.append((argumenti, kwargs))
            return stvarni(argumenti, **kwargs)

        with mock.patch("mediji.video.subprocess.run", side_effect=zapisi):
            obradi_medij(medij.pk)
        self.assertGreaterEqual(len(pozivi), 3)
        for argumenti, kwargs in pozivi:
            self.assertIsInstance(argumenti, list)
            self.assertIn("timeout", kwargs)
            self.assertNotIn("shell", kwargs)
            self.assertIn("-protocol_whitelist", argumenti)
            ulaz = Path(argumenti[argumenti.index("-i") + 1] if "-i" in argumenti else argumenti[-1])
            self.assertIn(ulaz.name, {"izvornik", "video.mp4"})
            self.assertTrue(ulaz.parent.name.startswith("vjecnaspomen-"))

    def test_timeout_daje_gresku(self):
        medij = self.poslan((DATOTEKE / "test.mp4").read_bytes())
        with mock.patch("mediji.video.subprocess.run", side_effect=subprocess.TimeoutExpired("ffprobe", 60)):
            self.assertEqual(obradi_medij(medij.pk), "greška")
        medij.refresh_from_db()
        self.assertIn("predugo", medij.poruka_greske)

    def test_prepoznavanje_spremnika(self):
        with tempfile.NamedTemporaryFile() as datoteka:
            datoteka.write(b"\x00\x00\x00\x18ftypqt  ")
            datoteka.flush()
            self.assertEqual(video.demuxer(Path(datoteka.name)), "mov")
