"""Što posjetitelj smije vidjeti od medija (P-31).

Filtrira se ovdje, a ne u predlošku: u obradi, s greškom i skriveni mediji
uopće ne dolaze do predloška. Linkovi (`.url`) su potpisani i vrijede sat vremena.
"""

from django.http import Http404

from .models import Medij


def vidljivi(pokojnik):
    return pokojnik.mediji.filter(status=Medij.Status.GOTOV, skriven=False)


def je_profilna(medij, pokojnik) -> bool:
    """Profilna se prikazuje samo ako je vidljiva slika baš tog pokojnika.

    Polje profilna_slika može (npr. kroz admin) pokazivati i na video ili na
    medij drugog pokojnika, pa ga ne smijemo prikazati naslijepo.
    """
    return (
        medij.pk == pokojnik.profilna_slika_id
        and medij.pokojnik_id == pokojnik.pk
        and medij.vrsta == Medij.Vrsta.SLIKA
        and medij.status == Medij.Status.GOTOV
        and not medij.skriven
    )


def za_profil(pokojnik) -> dict:
    mediji = list(vidljivi(pokojnik))
    # Traži se među već dohvaćenim medijima: profilna ne dodaje upit.
    profilna = next((m for m in mediji if je_profilna(m, pokojnik)), None)
    return {
        "slike": [m for m in mediji if m.vrsta == Medij.Vrsta.SLIKA],
        "videi": [m for m in mediji if m.vrsta == Medij.Vrsta.VIDEO],
        "profilna_slika": profilna,
    }


def oznaci_profilne(pokojnici) -> None:
    """Svakom pokojniku s popisa dodaje `vidljiva_profilna` (Medij ili None).

    Jedan upit za cijeli popis, i to samo ako netko uopće ima profilnu.
    """
    pokojnici = list(pokojnici)
    ids = [p.profilna_slika_id for p in pokojnici if p.profilna_slika_id]
    mediji = {}
    if ids:
        mediji = {
            m.pk: m
            for m in Medij.objects.filter(
                pk__in=ids, pokojnik__in=pokojnici, status=Medij.Status.GOTOV, skriven=False
            )
        }
    for pokojnik in pokojnici:
        medij = mediji.get(pokojnik.profilna_slika_id)
        pokojnik.vidljiva_profilna = medij if medij and je_profilna(medij, pokojnik) else None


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
