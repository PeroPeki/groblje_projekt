"""Gotova slika bez sličice (npr. ručno postavljena u adminu) ne smije srušiti profil."""

from .test_pohrana import BezMreze
from .test_prikaz import MedijiBaza


class SlikaBezSliciceTest(BezMreze, MedijiBaza):
    def test_galerija_koristi_obradjenu_sliku_kad_nema_slicice(self):
        slika = self.medij()
        slika.slicica = ""
        slika.save(update_fields=["slicica"])
        self.upisi_lozinku()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/")
        self.assertEqual(odgovor.status_code, 200)
