"""Dopuštene vrste datoteka i ograničenja po datoteci i po grobu (odluke 12 i 18).

Sve se provjerava na poslužitelju. Brojevi su u settings.py (MEDIJI_*).
"""

import math
from dataclasses import dataclass

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.utils.translation import gettext as _

from .models import Medij

MIME_VRSTE = {
    "image/jpeg": Medij.Vrsta.SLIKA,
    "image/png": Medij.Vrsta.SLIKA,
    "image/heic": Medij.Vrsta.SLIKA,
    "image/heif": Medij.Vrsta.SLIKA,
    "image/webp": Medij.Vrsta.SLIKA,
    "video/mp4": Medij.Vrsta.VIDEO,
    "video/quicktime": Medij.Vrsta.VIDEO,
    "video/webm": Medij.Vrsta.VIDEO,
}

# iPhone za HEIC ponekad šalje prazan MIME tip: tada vrstu određuje nastavak.
NASTAVCI = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "heic": "image/heic",
    "heif": "image/heif",
    "webp": "image/webp",
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
}


class GreskaUploada(Exception):
    """Poruka za korisnika, na hrvatskom."""


def odredi_mime(mime: str, naziv: str) -> str:
    mime = (mime or "").strip().lower()
    if mime in ("", "application/octet-stream"):
        nastavak = naziv.rsplit(".", 1)[-1].lower() if "." in naziv else ""
        mime = NASTAVCI.get(nastavak, "")
    if mime not in MIME_VRSTE:
        raise GreskaUploada(_("Ova vrsta datoteke nije podržana. Pošaljite sliku ili video."))
    return mime


def provjeri_velicinu(vrsta: str, velicina) -> int:
    if isinstance(velicina, bool) or not isinstance(velicina, int) or velicina <= 0:
        raise GreskaUploada(_("Datoteka je prazna ili joj se ne može odrediti veličina."))
    if vrsta == Medij.Vrsta.SLIKA and velicina > settings.MEDIJI_MAX_SLIKA_BAJTOVA:
        raise GreskaUploada(
            _("Slika je veća od %(mb)s MB. Pošaljite manju sliku.")
            % {"mb": settings.MEDIJI_MAX_SLIKA_BAJTOVA // 1024**2}
        )
    if vrsta == Medij.Vrsta.VIDEO and velicina > settings.MEDIJI_MAX_VIDEO_BAJTOVA:
        raise GreskaUploada(
            _("Video je veći od %(gb)s GB. Skratite ga i pošaljite ponovno.")
            % {"gb": settings.MEDIJI_MAX_VIDEO_BAJTOVA // 1024**3}
        )
    return velicina


@dataclass
class Iskoristenost:
    slika: int
    bajtova: int
    video_sekundi: int

    @property
    def max_slika(self):
        return settings.MEDIJI_MAX_SLIKA_PO_GROBU

    @property
    def max_bajtova(self):
        return settings.MEDIJI_MAX_BAJTOVA_PO_GROBU

    @property
    def max_video_sekundi(self):
        return settings.MEDIJI_MAX_VIDEO_SEKUNDI_PO_GROBU

    @property
    def video_minuta(self):
        # Zaokruženo naviše: video od 20 sekundi ne smije pisati „0 minuta”.
        return math.ceil(self.video_sekundi / 60)

    @property
    def max_video_minuta(self):
        return self.max_video_sekundi // 60

    @property
    def postotak_slika(self):
        return min(100, round(100 * self.slika / self.max_slika))

    @property
    def postotak_videa(self):
        return min(100, round(100 * self.video_sekundi / self.max_video_sekundi))

    @property
    def postotak_prostora(self):
        return min(100, round(100 * self.bajtova / self.max_bajtova))


def iskoristenost(grob, osim=None) -> Iskoristenost:
    """Potrošnja groba. Broje se i mediji koji još čekaju upload ili obradu
    (rezervirano mjesto), a ne broje se oni s greškom."""
    skup = Medij.objects.filter(pokojnik__grob=grob).exclude(status=Medij.Status.GRESKA)
    if osim is not None:
        skup = skup.exclude(pk=osim.pk)
    zbroj = skup.aggregate(
        slika=Count("pk", filter=Q(vrsta=Medij.Vrsta.SLIKA)),
        bajtova=Sum("velicina_bajtova"),
        sekundi=Sum("trajanje_sekundi", filter=Q(vrsta=Medij.Vrsta.VIDEO)),
    )
    return Iskoristenost(zbroj["slika"], zbroj["bajtova"] or 0, zbroj["sekundi"] or 0)


def provjeri_kvotu(grob, vrsta: str, velicina: int) -> None:
    """Poziva se dok je grob zaključan (select_for_update), da dva istovremena
    zahtjeva ne mogu zajedno prijeći ograničenje."""
    stanje = iskoristenost(grob)
    if vrsta == Medij.Vrsta.SLIKA and stanje.slika >= stanje.max_slika:
        raise GreskaUploada(
            _("Grob već ima najviše dopuštenih %(broj)s slika. Obrišite neku sliku pa pokušajte ponovno.")
            % {"broj": stanje.max_slika}
        )
    if vrsta == Medij.Vrsta.VIDEO and stanje.video_sekundi >= stanje.max_video_sekundi:
        raise GreskaUploada(
            _("Grob već ima %(min)s minuta videa, koliko je najviše dopušteno.")
            % {"min": stanje.max_video_minuta}
        )
    if stanje.bajtova + velicina > stanje.max_bajtova:
        raise GreskaUploada(_("Za ovu datoteku nema dovoljno mjesta. Obrišite nešto pa pokušajte ponovno."))
