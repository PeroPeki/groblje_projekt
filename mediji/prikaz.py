"""Što posjetitelj smije vidjeti od medija (P-31).

Filtrira se ovdje, a ne u predlošku: u obradi, s greškom i skriveni mediji
uopće ne dolaze do predloška. Linkovi (`.url`) su potpisani i vrijede sat vremena.
"""

from django.http import Http404

from .models import Medij


def vidljivi(pokojnik):
    return pokojnik.mediji.filter(status=Medij.Status.GOTOV, skriven=False)


def za_profil(pokojnik) -> dict:
    mediji = list(vidljivi(pokojnik))
    profilna = next((m for m in mediji if m.pk == pokojnik.profilna_slika_id), None)
    return {
        "slike": [m for m in mediji if m.vrsta == Medij.Vrsta.SLIKA],
        "videi": [m for m in mediji if m.vrsta == Medij.Vrsta.VIDEO],
        "profilna_slika": profilna,
    }


def za_veliki_prikaz(pokojnik, medij_id) -> dict:
    """Jedna slika s prethodnom i sljedećom. Tuđa ili skrivena slika je 404."""
    slike = list(vidljivi(pokojnik).filter(vrsta=Medij.Vrsta.SLIKA))
    indeks = next((i for i, s in enumerate(slike) if s.pk == medij_id), None)
    if indeks is None:
        raise Http404
    return {
        "slika": slike[indeks],
        "prethodna": slike[indeks - 1] if indeks > 0 else None,
        "sljedeca": slike[indeks + 1] if indeks + 1 < len(slike) else None,
        "redni_broj": indeks + 1,
        "ukupno": len(slike),
    }
