"""Osvježavanje popisa medija dok traje obrada (Kvaliteta).

Prije se svakih 5 s zamjenjivao cijeli popis, pa i polje opisa u koje vlasnik
upravo piše. Sada se osvježava samo redak medija u obradi.
"""

import re

from django.test import TestCase

from mediji.models import Medij

from .pomocno import napravi_grob

HTMX = {"HX-Request": "true"}


def element(html, id_):
    """Početna oznaka elementa s danim id-em (atributi su dovoljni za provjeru)."""
    nadjeno = re.search(r'<[a-z]+[^>]*\bid="%s"[^>]*>' % re.escape(id_), html)
    return nadjeno.group(0) if nadjeno else ""


class OsvjezavanjeRetkaTest(TestCase):
    def setUp(self):
        self.grob, self.pokojnik, self.ana = napravi_grob("OSV234", "ana@example.com")
        self.tudji_grob, self.tudji_pokojnik, _ = napravi_grob("OSV235", "boris@example.com", naziv="Tuđi")
        self.client.force_login(self.ana)
        self.gotov = Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="gotov", redoslijed=1)
        self.u_obradi = Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="u_obradi", redoslijed=2)

    def popis(self, **kwargs):
        return self.client.get(f"/vlasnik/OSV234/pokojnik/{self.pokojnik.pk}/mediji/", **kwargs)

    def redak(self, medij_id, **kwargs):
        return self.client.get(f"/vlasnik/OSV234/mediji/{medij_id}/", **kwargs)

    def test_cijeli_popis_se_ne_osvjezava_svakih_5_s(self):
        html = self.popis().content.decode()
        popis = element(html, "mediji")
        self.assertIn('hx-trigger="medij-poslan from:body"', popis)
        self.assertNotIn("every", popis)

    def test_osvjezava_se_samo_redak_u_obradi(self):
        html = self.popis().content.decode()
        u_obradi = element(html, f"medij-{self.u_obradi.pk}")
        self.assertIn(f'hx-get="/vlasnik/OSV234/mediji/{self.u_obradi.pk}/"', u_obradi)
        self.assertIn('hx-trigger="every 5s"', u_obradi)
        self.assertIn('hx-swap="outerHTML"', u_obradi)
        gotov = element(html, f"medij-{self.gotov.pk}")
        self.assertNotIn("hx-get", gotov)
        self.assertNotIn("every", gotov)

    def test_polje_opisa_se_cuva_pri_osvjezavanju_popisa(self):
        # hx-preserve: kad se nakon slanja osvježi cijeli popis, HTMX zadrži postojeće polje
        # (s tekstom koji se upravo piše), a za to polje treba stalan id.
        polje = element(self.popis().content.decode(), f"opis-{self.gotov.pk}")
        self.assertIn("hx-preserve", polje)
        self.assertIn('name="opis"', polje)

    def test_redak_dok_obrada_traje(self):
        odgovor = self.redak(self.u_obradi.pk, headers=HTMX)
        self.assertEqual(odgovor.status_code, 200)
        self.assertTemplateUsed(odgovor, "vlasnik/_medij_redak.html")
        html = odgovor.content.decode()
        self.assertNotIn("<html", html)
        self.assertIn('hx-trigger="every 5s"', html)
        self.assertNotIn("hx-swap-oob", html)
        self.assertNotIn(f'id="medij-{self.gotov.pk}"', html)

    def test_redak_nakon_obrade_prestaje_osvjezavanje_i_javlja_rezultat(self):
        Medij.objects.filter(pk=self.u_obradi.pk).update(status="gotov", trajanje_sekundi=90)
        html = self.redak(self.u_obradi.pk, headers=HTMX).content.decode()
        self.assertNotIn("every 5s", html)
        self.assertIn(f'id="opis-{self.u_obradi.pk}"', html)
        # Traka iskorištenosti (video sada ima trajanje) i obavijest idu izvan retka.
        self.assertIn('id="iskoristenost" class="space-y-1 text-base" hx-swap-oob="true"', html)
        self.assertIn("1 od 300 slika, 2 od 20 minuta videa", html)
        self.assertIn('id="mediji-obavijest" hx-swap-oob="innerHTML"', html)
        self.assertIn("Video: obrada je gotova.", html)

    def test_redak_s_greskom(self):
        Medij.objects.filter(pk=self.u_obradi.pk).update(status="greska", poruka_greske="Video je dulji od 5 minuta.")
        html = self.redak(self.u_obradi.pk, headers=HTMX).content.decode()
        self.assertNotIn("every 5s", html)
        self.assertIn("Video je dulji od 5 minuta.", html)
        self.assertIn("Video: obrada nije uspjela.", html)

    def test_obrisan_ili_tudji_medij_zaustavlja_osvjezavanje(self):
        tudji = Medij.objects.create(pokojnik=self.tudji_pokojnik, vrsta="slika", status="u_obradi")
        for medij_id in (999999, tudji.pk):
            with self.subTest(medij_id=medij_id):
                odgovor = self.redak(medij_id, headers=HTMX)
                # 286: HTMX prestaje osvježavati, a prazan odgovor uklanja redak.
                self.assertEqual(odgovor.status_code, 286)
                self.assertEqual(odgovor.content, b"")

    def test_bez_htmx_a_cijela_stranica_medija(self):
        odgovor = self.redak(self.u_obradi.pk)
        self.assertTemplateUsed(odgovor, "vlasnik/mediji.html")
        self.assertContains(odgovor, f'id="medij-{self.gotov.pk}"')
        tudji = Medij.objects.create(pokojnik=self.tudji_pokojnik, vrsta="slika", status="u_obradi")
        self.assertEqual(self.redak(tudji.pk).status_code, 404)

    def test_tudji_grob_404(self):
        tudji = Medij.objects.create(pokojnik=self.tudji_pokojnik, vrsta="slika", status="u_obradi")
        odgovor = self.client.get(f"/vlasnik/OSV235/mediji/{tudji.pk}/", headers=HTMX)
        self.assertEqual(odgovor.status_code, 404)

    def test_broj_upita_retka_je_stalan(self):
        # sesija, korisnik, grob (dekorator), medij s pokojnikom
        with self.assertNumQueries(4):
            self.redak(self.u_obradi.pk, headers=HTMX)
        Medij.objects.filter(pk=self.u_obradi.pk).update(status="gotov")
        with self.assertNumQueries(5):  # + iskorištenost groba
            self.redak(self.u_obradi.pk, headers=HTMX)

    def test_obicna_forma_opisa_i_dalje_radi(self):
        odgovor = self.client.post(f"/vlasnik/OSV234/mediji/{self.gotov.pk}/opis/", {"opis": "Baka"})
        self.assertRedirects(odgovor, f"/vlasnik/OSV234/pokojnik/{self.pokojnik.pk}/mediji/")
        self.gotov.refresh_from_db()
        self.assertEqual(self.gotov.opis, "Baka")
