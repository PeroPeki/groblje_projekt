"""Zajednički podaci za testove medija. Testovi ne zovu stvarni R2."""

import shutil
import tempfile
from pathlib import Path

from django.test import override_settings

from jezgra.models import Grob, Partner, Plocica, Pokojnik, SerijaPlocica
from korisnici.models import Korisnik

DATOTEKE = Path(__file__).parent / "datoteke"


def napravi_grob(kod, email, naziv="Obitelj Medić", lozinka="lozinka-groba"):
    korisnik, _ = Korisnik.objects.get_or_create(email=email, defaults={"username": email})
    partner, _ = Partner.objects.get_or_create(naziv="Gradsko groblje Primjerovo")
    serija, _ = SerijaPlocica.objects.get_or_create(
        oznaka="TEST-MED", defaults={"partner": partner, "broj_komada": 5}
    )
    plocica = Plocica.objects.create(
        serija=serija, kod=kod, aktivacijski_kod_hash="!", status=Plocica.Status.AKTIVIRANA
    )
    grob = Grob(
        plocica=plocica,
        partner=partner,
        naziv=naziv,
        oznaka_grobnog_mjesta="Polje X, red 9, br. 99",
        vlasnik_ime="Stjepan Medić",
        kontakt_za_prijavu=korisnik,
    )
    grob.postavi_lozinku(lozinka)
    grob.save()
    pokojnik = Pokojnik.objects.create(grob=grob, ime="Ivana", prezime="Medić")
    return grob, pokojnik, korisnik


class PrivremeniMediji:
    """Mixin: svaki test piše u svoju privremenu mapu, nikad u pravu media/."""

    def setUp(self):
        super().setUp()
        self._mapa = tempfile.mkdtemp(prefix="mediji-test-")
        self._postavke = override_settings(MEDIA_ROOT=self._mapa)
        self._postavke.enable()

    def tearDown(self):
        self._postavke.disable()
        shutil.rmtree(self._mapa, ignore_errors=True)
        super().tearDown()

    @property
    def media_root(self) -> Path:
        return Path(self._mapa)
