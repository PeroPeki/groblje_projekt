"""Obrada poslanih medija u pozadinskom zadatku (P-29, P-30).

Izvornik se preuzima u privremenu mapu pod našim imenom, obrađuje i briše iz
`ulaz/`. Greška u jednoj datoteci postavlja status „greška” i nikad ne ruši
radni proces.
"""

import io
import logging
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils.translation import gettext as _
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from jezgra.models import Pokojnik

from . import pohrana
from .models import Medij

log = logging.getLogger(__name__)

register_heif_opener()

# Zlonamjerna ili golema slika ne smije potrošiti svu memoriju. 80 milijuna
# piksela je više od bilo koje fotografije s mobitela (200 MP ima tek nekoliko).
MAX_PIKSELA = 80_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIKSELA
FORMATI_SLIKE = ("JPEG", "PNG", "WEBP", "HEIF")
SLICICA_PX = 600


class GreskaObrade(Exception):
    """Poruka za korisnika. obrisi_izvornik=True kad ponovni pokušaj nema smisla."""

    def __init__(self, poruka, obrisi_izvornik=False):
        super().__init__(poruka)
        self.obrisi_izvornik = obrisi_izvornik


# --- Slike -------------------------------------------------------------------------


def obradi_sliku(izvor) -> tuple[bytes, bytes, int, int]:
    """Vraća (WebP do 2048 px, sličica do 600 px, širina, visina). Bez EXIF-a i GPS-a."""
    najvise = settings.MEDIJI_MAX_STRANICA_SLIKE_PX
    try:
        with Image.open(izvor, formats=FORMATI_SLIKE) as slika:
            if slika.width * slika.height > MAX_PIKSELA:
                raise GreskaObrade(
                    _("Slika je prevelika. Smanjite je ili pošaljite drugu sliku."), obrisi_izvornik=True
                )
            slika = ImageOps.exif_transpose(slika)  # ispravna orijentacija
            ima_prozirnost = slika.mode in ("RGBA", "LA", "PA") or "transparency" in slika.info
            slika = slika.convert("RGBA" if ima_prozirnost else "RGB")
            # Zadržava se samo profil boja. EXIF (GPS, model mobitela, vrijeme) i XMP
            # ne smiju u novu datoteku, pa se brišu svi ostali podaci slike.
            icc = slika.info.get("icc_profile")
            slika.info = {}
            dodatno = {"icc_profile": icc} if icc else {}
            slika.thumbnail((najvise, najvise))
            sirina, visina = slika.size
            velika = io.BytesIO()
            slika.save(velika, "WEBP", quality=82, **dodatno)
            slika.thumbnail((SLICICA_PX, SLICICA_PX))
            mala = io.BytesIO()
            slika.save(mala, "WEBP", quality=75, **dodatno)
    except GreskaObrade:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as greska:
        raise GreskaObrade(
            _("Slika je prevelika. Smanjite je ili pošaljite drugu sliku."), obrisi_izvornik=True
        ) from greska
    except Exception as greska:
        # Izvornik ostaje za ponovni pokušaj (npr. nakon nadogradnje Pillowa).
        raise GreskaObrade(
            _("Datoteku nije moguće otvoriti kao sliku. Pošaljite je ponovno ili odaberite drugu.")
        ) from greska
    return velika.getvalue(), mala.getvalue(), sirina, visina


def _obradi_sliku_medija(medij, izvor: Path) -> dict:
    velika, mala, sirina, visina = obradi_sliku(izvor)
    return {
        "datoteka": ("slika.webp", velika),
        "slicica": ("slicica.webp", mala),
        "polja": {"sirina": sirina, "visina": visina, "velicina_bajtova": len(velika) + len(mala)},
    }


# --- Zajednički tok ----------------------------------------------------------------


def _preuzmi(kljuc: str, odrediste: Path) -> None:
    with default_storage.open(kljuc, "rb") as izvor, open(odrediste, "wb") as cilj:
        shutil.copyfileobj(izvor, cilj, 1024 * 1024)


def _oznaci_gresku(medij, poruka, obrisi_izvornik):
    azurirano = Medij.objects.filter(pk=medij.pk, status=Medij.Status.U_OBRADI).update(
        status=Medij.Status.GRESKA, poruka_greske=poruka
    )
    if azurirano and obrisi_izvornik:
        pohrana.obrisi(medij.kljuc_izvornika)


def _spremi_rezultat(medij, rezultat) -> bool:
    """Sprema obrađene datoteke. Ako je medij u međuvremenu obrisan, briše ih."""
    imena = {}
    for polje in ("datoteka", "slicica"):
        if rezultat.get(polje):
            naziv, sadrzaj = rezultat[polje]
            putanja = pohrana.putanja_medija(medij, naziv)
            if isinstance(sadrzaj, Path):  # video se ne učitava cijeli u memoriju
                with open(sadrzaj, "rb") as datoteka:
                    imena[polje] = default_storage.save(putanja, File(datoteka))
            else:
                imena[polje] = default_storage.save(putanja, ContentFile(sadrzaj))
    with transaction.atomic():
        # update() umjesto save(): save() bi obrisani medij ponovno stvorio.
        azurirano = Medij.objects.filter(pk=medij.pk, status=Medij.Status.U_OBRADI).update(
            status=Medij.Status.GOTOV, poruka_greske="", **imena, **rezultat["polja"]
        )
        if azurirano and medij.vrsta == Medij.Vrsta.SLIKA:
            # Prva gotova slika postaje profilna, ako je pokojnik još nema.
            Pokojnik.objects.filter(pk=medij.pokojnik_id, profilna_slika__isnull=True).update(
                profilna_slika_id=medij.pk
            )
    if not azurirano:
        for ime in imena.values():
            pohrana.obrisi(ime)
        return False
    pohrana.obrisi(medij.kljuc_izvornika)
    return True


def obradi_medij(medij_id) -> str:
    medij = Medij.objects.filter(pk=medij_id, status=Medij.Status.U_OBRADI).first()
    if medij is None:
        return "preskočeno"
    try:
        with tempfile.TemporaryDirectory(prefix="vjecnaspomen-") as mapa:
            mapa = Path(mapa)
            izvor = mapa / "izvornik"  # naše ime, nikad naziv datoteke od korisnika
            _preuzmi(medij.kljuc_izvornika, izvor)
            if medij.vrsta == Medij.Vrsta.SLIKA:
                rezultat = _obradi_sliku_medija(medij, izvor)
            else:
                from .video import obradi_video_medija

                rezultat = obradi_video_medija(medij, izvor, mapa)
            return "gotovo" if _spremi_rezultat(medij, rezultat) else "obrisan"
    except GreskaObrade as greska:
        _oznaci_gresku(medij, str(greska), greska.obrisi_izvornik)
        return "greška"
    except Exception:
        log.exception("Obrada medija %s nije uspjela.", medij_id)
        # Izvornik ostaje, da administrator može ponovno pokrenuti obradu (P-35).
        _oznaci_gresku(medij, _("Obrada nije uspjela. Pokušajte ponovno kasnije."), False)
        return "greška"
