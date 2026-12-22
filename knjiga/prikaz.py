"""Podaci knjige sjećanja za profil pokojnika (poziva ih pristup.views.profil).

Zasebna datoteka, a ne knjiga/views.py, jer knjiga/views.py uvozi pristup.views,
pa bi uvoz u suprotnom smjeru bio kružni.
"""

from .forms import PorukaForm
from .models import PorukaSjecanja


def odobrene_poruke(pokojnik):
    """Poruke koje posjetitelj smije vidjeti: odobrio ih je vlasnik, a nismo ih sakrili mi."""
    return pokojnik.poruke.filter(status=PorukaSjecanja.Status.ODOBRENA, skrivena=False).order_by(
        "-stvoreno", "-pk"
    )


def podaci_za_knjigu(pokojnik) -> dict:
    return {"poruke": odobrene_poruke(pokojnik), "forma": PorukaForm()}
