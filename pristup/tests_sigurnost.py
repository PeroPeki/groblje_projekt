"""Sigurnosni pregled (docs/sigurnosni_pregled.md): nalazi u javnom dijelu.

Svaki test pokazuje jedan nalaz; popravak je u kodu uz koji test stoji.
"""

from django.test import TestCase

from mediji.tests.test_prikaz import MedijiBaza



class SlikaBezPredmemorijeTest(MedijiBaza):
    """S-1: veliki prikaz slike nije imao never_cache ni sensitive_post_parameters.

    Stranica prikazuje privatni sadržaj (iza lozinke) i prima lozinku sa
    zaključanog ekrana, kao profil. Bez never_cache preglednik je smije spremiti,
    pa ostaje vidljiva na zajedničkom uređaju i nakon „Odjavi sve uređaje”.
    """

    def test_veliki_prikaz_se_ne_sprema_u_predmemoriju(self):
        slika = self.medij()
        self.upisi_lozinku()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/slika/{slika.pk}/")
        self.assertEqual(odgovor.status_code, 200)
        self.assertIn("no-store", odgovor.headers.get("Cache-Control", ""))
        self.assertIn("private", odgovor.headers.get("Cache-Control", ""))

    def test_zakljucani_ekran_velikog_prikaza_se_ne_sprema(self):
        slika = self.medij()
        odgovor = self.client.get(f"/g/MED289/{self.pokojnik.pk}/slika/{slika.pk}/")
        self.assertTemplateUsed(odgovor, "javno/zakljucano.html")
        self.assertIn("no-store", odgovor.headers.get("Cache-Control", ""))

    def test_lozinka_poslana_na_veliki_prikaz_ne_ide_u_izvjestaj_o_gresci(self):
        slika = self.medij()
        odgovor = self.client.post(
            f"/g/MED289/{self.pokojnik.pk}/slika/{slika.pk}/", {"lozinka": "pogresna-lozinka"}
        )
        self.assertEqual(odgovor.wsgi_request.sensitive_post_parameters, ("lozinka",))


class SveJavneStraniceBezPredmemorijeTest(MedijiBaza):
    """Opće pravilo uz S-1: svaka javna stranica iza lozinke ima never_cache."""

    def test_svaka_stranica_iza_lozinke(self):
        slika = self.medij()
        p = self.pokojnik.pk
        adrese = [
            "/g/MED289/",
            f"/g/MED289/{p}/",
            f"/g/MED289/{p}/slika/{slika.pk}/",
            f"/g/MED289/{p}/prijavi/",
            f"/g/MED289/{p}/prijavi/poslano/",
            "/g/MED289/zahtjev/",
        ]
        for prijavljen in (False, True):
            if prijavljen:
                self.upisi_lozinku()
            for adresa in adrese:
                with self.subTest(adresa=adresa, prijavljen=prijavljen):
                    odgovor = self.client.get(adresa)
                    self.assertIn("no-store", odgovor.headers.get("Cache-Control", ""))


class IzvozNijeUGituTest(TestCase):
    """S-4: `izvezi_grob` bez --izlaz piše izvoz-<KOD>.zip u trenutnu mapu.

    Repozitorij je javan, a ZIP sadrži biografije, slike i poruke: zadano ime
    mora biti u .gitignore, da ga `git add -A` ne pošalje na GitHub.
    """

    def test_zadano_ime_izvoza_je_u_gitignore(self):
        from fnmatch import fnmatch
        from pathlib import Path

        from django.conf import settings

        uzorci = [
            red.strip()
            for red in (Path(settings.BASE_DIR) / ".gitignore").read_text().splitlines()
            if red.strip() and not red.startswith("#")
        ]
        self.assertTrue(any(fnmatch("izvoz-K7M4QX.zip", u) for u in uzorci), uzorci[-5:])
        self.assertTrue(any(fnmatch("izvoz-K7M4QX.zip.dio", u) for u in uzorci))
