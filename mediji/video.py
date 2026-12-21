"""Obrada videa: ffprobe za trajanje, ffmpeg u 720p H.264/AAC (P-30).

Sigurnost:
- ffmpeg i ffprobe dobivaju argumente kao listu, uz timeout, i samo putanje u
  našoj privremenoj mapi (`izvornik`, `video.mp4`), nikad naziv od korisnika.
- Prije pokretanja se iz prvih bajtova određuje spremnik (MP4/MOV ili
  WebM/Matroska) i ffmpegu se zadaje točno taj demuxer, uz
  `-protocol_whitelist file`. Tako datoteka koja je zapravo playlista (HLS,
  concat) ne može natjerati ffmpeg da čita druge datoteke ili adrese.
- `-map_metadata -1` uklanja metapodatke, među njima i lokaciju snimanja.
"""

import json
import logging
import math
import subprocess
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils.translation import gettext as _

from jezgra.models import Grob

from .kvote import iskoristenost
from .models import Medij
from .obrada import GreskaObrade, obradi_sliku

log = logging.getLogger(__name__)

ATOMI_MOV = {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}
POTPIS_MATROSKA = b"\x1a\x45\xdf\xa3"
TIMEOUT_PROBE = 60
TIMEOUT_PRETVORBE = 1500  # manje od Q_CLUSTER["timeout"] (1800)


def demuxer(putanja: Path) -> str:
    with open(putanja, "rb") as datoteka:
        pocetak = datoteka.read(12)
    if len(pocetak) >= 8 and pocetak[4:8] in ATOMI_MOV:
        return "mov"  # isti demuxer čita MP4, MOV, M4V i 3GP
    if pocetak.startswith(POTPIS_MATROSKA):
        return "matroska"  # i WebM
    raise GreskaObrade(_("Datoteka nije video koji podržavamo (MP4, MOV ili WebM)."), obrisi_izvornik=True)


def _pokreni(argumenti: list[str], timeout: int) -> str:
    try:
        rezultat = subprocess.run(
            argumenti, capture_output=True, text=True, check=True, timeout=timeout, stdin=subprocess.DEVNULL
        )
    except subprocess.CalledProcessError as greska:
        log.warning("%s nije uspio: %s", Path(argumenti[0]).name, (greska.stderr or "")[-2000:])
        raise GreskaObrade(_("Video nije moguće obraditi. Pošaljite ga ponovno ili odaberite drugi.")) from greska
    except subprocess.TimeoutExpired as greska:
        raise GreskaObrade(_("Obrada videa trajala je predugo. Pokušajte s kraćim videom.")) from greska
    return rezultat.stdout


def podaci_videa(putanja: Path, format_: str) -> dict:
    """Trajanje (s) i dimenzije prvog video zapisa."""
    izlaz = _pokreni(
        [
            settings.FFPROBE, "-v", "error", "-protocol_whitelist", "file", "-f", format_,
            "-show_entries", "format=duration:stream=codec_type,width,height",
            "-of", "json", str(putanja),
        ],
        TIMEOUT_PROBE,
    )
    try:
        podaci = json.loads(izlaz)
        video = next(s for s in podaci.get("streams", []) if s.get("codec_type") == "video")
        trajanje = float(podaci["format"]["duration"])
    except (ValueError, KeyError, StopIteration, TypeError) as greska:
        raise GreskaObrade(_("Datoteka ne sadrži video koji možemo pročitati."), obrisi_izvornik=True) from greska
    if not math.isfinite(trajanje) or trajanje <= 0:
        raise GreskaObrade(_("Datoteka ne sadrži video koji možemo pročitati."), obrisi_izvornik=True)
    return {"trajanje": trajanje, "sirina": int(video.get("width") or 0), "visina": int(video.get("height") or 0)}


def _rezerviraj_trajanje(medij, sekundi: int) -> None:
    """Grob smije imati najviše 20 minuta videa. Provjera i upis su pod
    zaključanim grobom, da dva videa ne prođu istovremeno."""
    with transaction.atomic():
        grob = Grob.objects.select_for_update().get(pk=medij.pokojnik.grob_id)
        ostalo = iskoristenost(grob, osim=medij).video_sekundi
        if ostalo + sekundi > settings.MEDIJI_MAX_VIDEO_SEKUNDI_PO_GROBU:
            raise GreskaObrade(
                _("Grob bi imao više od %(min)s minuta videa. Skratite video ili obrišite neki drugi.")
                % {"min": settings.MEDIJI_MAX_VIDEO_SEKUNDI_PO_GROBU // 60},
                obrisi_izvornik=True,
            )
        Medij.objects.filter(pk=medij.pk).update(trajanje_sekundi=sekundi)


def obradi_video_medija(medij, izvor: Path, mapa: Path) -> dict:
    format_ = demuxer(izvor)
    podaci = podaci_videa(izvor, format_)
    sekundi = math.ceil(podaci["trajanje"])
    if podaci["trajanje"] > settings.MEDIJI_MAX_VIDEO_SEKUNDI:
        raise GreskaObrade(
            _("Video je dulji od %(min)s minuta. Skratite ga i pošaljite ponovno.")
            % {"min": settings.MEDIJI_MAX_VIDEO_SEKUNDI // 60},
            obrisi_izvornik=True,
        )
    _rezerviraj_trajanje(medij, sekundi)

    izlaz = mapa / "video.mp4"
    _pokreni(
        [
            settings.FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-protocol_whitelist", "file", "-f", format_, "-i", str(izvor),
            "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
            # Dulja stranica najviše 1280 px; manji video se ne povećava.
            "-vf", "scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            str(izlaz),
        ],
        TIMEOUT_PRETVORBE,
    )
    gotov = podaci_videa(izlaz, "mov")

    kadar = mapa / "kadar.jpg"
    _pokreni(
        [
            settings.FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-protocol_whitelist", "file", "-ss", f"{min(1.0, gotov['trajanje'] / 2):.3f}",
            "-f", "mov", "-i", str(izlaz), "-frames:v", "1", "-f", "image2", str(kadar),
        ],
        TIMEOUT_PROBE,
    )
    poster, _sicusna, _s, _v = obradi_sliku(kadar)

    return {
        "datoteka": ("video.mp4", izlaz),
        "slicica": ("kadar.webp", poster),
        "polja": {
            "sirina": gotov["sirina"],
            "visina": gotov["visina"],
            "trajanje_sekundi": sekundi,
            "velicina_bajtova": izlaz.stat().st_size + len(poster),
        },
    }
