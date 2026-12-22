"""Pristupačnost glavnih stranica (Kvaliteta, WCAG 2.1 AA).

Testni klijent prolazi kroz javni dio, čarobnjak, vlasnički dio i pregled
partnera, u praznom stanju, s podacima i s greškama u formi, a
jezgra.pristupacnost.problemi provjerava lang, h1 i redoslijed naslova, oznake
polja, povezane greške, alt, tekst gumba i linkova, kontrole videa, scope u
tablicama i poveznicu „Preskoči na sadržaj”. Čitač zaslona time nije isproban.
"""

from datetime import date

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from django.utils import timezone

from aktivacija.tests import AKT_KOD, PODACI_GROBA, napravi_plocicu
from jezgra.models import Pokojnik, Srodnik
from jezgra.pristupacnost import problemi
from knjiga.models import PorukaSjecanja
from korisnici.models import Korisnik
from mediji.models import Medij
from mediji.tests.pomocno import PrivremeniMediji, napravi_grob
from pristup.models import ZahtjevZaPristup

HTMX = {"HX-Request": "true"}


class ProvjeraMixin:
    def provjeri(self, odgovor, status=200, cijela_stranica=True):
        self.assertEqual(odgovor.status_code, status, odgovor.content[:300])
        self.assertEqual(problemi(odgovor.content.decode(), cijela_stranica), [])
        return odgovor


class ProvjeraPristupacnostiTest(TestCase):
    """Sama provjera mora uhvatiti tipične greške."""

    def test_provjera_hvata_greske(self):
        html = (
            '<html><body><a href="#sadrzaj">x</a><main id="sadrzaj"><h2>A</h2><h1>B</h1><h1>C</h1><h4>D</h4>'
            '<input name="bez_oznake"><img src="a.png"><button></button><a href="/">Ovdje</a>'
            '<video></video><table><tr><th>Mjesec</th></tr></table><script>x()</script>'
            '<input name="g" aria-invalid="true"><p aria-describedby="nema">x</p></main></body></html>'
        )
        nadjeno = " | ".join(problemi(html))
        for ocekivano in (
            "lang", "broj <h1> je 2", "prvi naslov je h2", "h1 pa h4", "bez_oznake", "nema alt",
            "<button> nema tekst", "nejasan tekst", "video nema kontrole", "nema scope",
            "umetnuta <script>", "nije povezana", 'aria-describedby="nema"',
        ):
            with self.subTest(ocekivano=ocekivano):
                self.assertIn(ocekivano, nadjeno)

    def test_ispravna_stranica_prolazi(self):
        html = (
            '<html lang="hr"><body><a href="#sadrzaj">Preskoči</a><main id="sadrzaj"><h1>A</h1><h2>B</h2>'
            '<label for="x">Ime</label><input id="x" name="ime"><label><input type="checkbox" name="c"> Da</label>'
            '<img src="a.png" alt=""><button>Spremi</button></main></body></html>'
        )
        self.assertEqual(problemi(html), [])


class JavniDioTest(ProvjeraMixin, PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.grob, self.marija, self.ana = napravi_grob("PRS234", "ana@example.com", naziv="Obitelj Probić")
        self.josip = Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Probić", redoslijed=2)
        self.prazni, self.prazni_pokojnik, _ = napravi_grob("PRS235", "boris@example.com", naziv="Prazan grob")
        Srodnik.objects.create(pokojnik=self.marija, vrsta_srodstva="suprug", povezani_pokojnik=self.josip)
        Srodnik.objects.create(
            pokojnik=self.marija, vrsta_srodstva="unuka", ime_i_prezime="Ana Probić", pristanak_na_prikaz=True
        )
        self.slika = self.medij("slika", opis="Na moru")
        self.medij("slika")
        self.medij("video", opis="Rođendan")
        self.marija.profilna_slika = self.slika
        self.marija.save()
        self.marija.datum_rodjenja = date(1940, 5, 1)
        PorukaSjecanja.objects.create(pokojnik=self.marija, ime_autora="Ivan", tekst="Počivaj u miru.", status="odobrena")

    def medij(self, vrsta, **polja):
        broj = Medij.objects.count()
        nastavak = "mp4" if vrsta == "video" else "webp"
        return Medij.objects.create(
            pokojnik=self.marija, vrsta=vrsta, status="gotov", redoslijed=broj + 1,
            datoteka=default_storage.save(f"grobovi/{self.grob.pk}/d{broj}.{nastavak}", ContentFile(b"x")),
            slicica=default_storage.save(f"grobovi/{self.grob.pk}/s{broj}.webp", ContentFile(b"y")),
            sirina=800, visina=600, **polja,
        )

    def test_zakljucani_ekran_i_pogresna_lozinka(self):
        self.provjeri(self.client.get("/g/PRS234/"))
        odgovor = self.provjeri(self.client.post("/g/PRS234/", {"lozinka": "kriva"}))
        self.assertContains(odgovor, 'aria-invalid="true"')

    def test_zahtjev_za_pristup(self):
        self.provjeri(self.client.get("/g/PRS234/zahtjev/"))
        odgovor = self.provjeri(self.client.post("/g/PRS234/zahtjev/", {"ime": ""}), status=400)
        self.assertContains(odgovor, 'aria-invalid="true"', status_code=400)
        self.provjeri(self.client.post("/g/PRS234/zahtjev/", {"ime": ""}, headers=HTMX), cijela_stranica=False)

    def test_neaktivirana_plocica_i_pogresan_kod(self):
        self.provjeri(self.client.get("/g/ZZZZZ9/"))
        self.provjeri(self.client.post("/aktivacija/ZZZZZ9/", {"aktivacijski_kod": "AAAA2222"}))

    def test_grob_profil_slika_i_prijava(self):
        self.client.post("/g/PRS234/", {"lozinka": "lozinka-groba"})
        self.provjeri(self.client.get("/g/PRS234/"))
        odgovor = self.provjeri(self.client.get(f"/g/PRS234/{self.marija.pk}/"))
        self.assertContains(odgovor, "<video")
        self.provjeri(self.client.get(f"/g/PRS234/{self.josip.pk}/"))  # prazna stanja
        self.provjeri(self.client.get(f"/g/PRS234/{self.marija.pk}/slika/{self.slika.pk}/"))
        self.provjeri(self.client.get(f"/g/PRS234/{self.marija.pk}/prijavi/?medij={self.slika.pk}"))
        self.provjeri(self.client.post(f"/g/PRS234/{self.marija.pk}/prijavi/", {"opis": ""}), status=400)
        self.provjeri(self.client.get(f"/g/PRS234/{self.marija.pk}/prijavi/poslano/"))
        self.provjeri(self.client.post(f"/g/PRS234/{self.marija.pk}/knjiga/", {"tekst": ""}), status=400)
        self.provjeri(
            self.client.post(f"/g/PRS234/{self.marija.pk}/knjiga/", {"tekst": ""}, headers=HTMX), cijela_stranica=False
        )
        poruka = {"ime_autora": "Eva", "tekst": "Sjećam se."}
        self.provjeri(self.client.post(f"/g/PRS234/{self.marija.pk}/knjiga/", poruka))  # poslano, bez HTMX-a

    def test_grob_bez_pokojnika(self):
        self.prazni_pokojnik.delete()
        self.client.post("/g/PRS235/", {"lozinka": "lozinka-groba"})
        self.provjeri(self.client.get("/g/PRS235/"))

    def test_stranica_nije_pronadjena(self):
        self.provjeri(self.client.get("/ovo-ne-postoji/"), status=404)


class CarobnjakTest(ProvjeraMixin, TestCase):
    def test_svi_koraci(self):
        from aktivacija.tests import napravi_seriju

        napravi_plocicu(napravi_seriju(), "CAR234")
        self.provjeri(self.client.get("/g/CAR234/"))
        self.client.post("/aktivacija/CAR234/", {"aktivacijski_kod": AKT_KOD})
        self.provjeri(self.client.get("/aktivacija/CAR234/grob/"))
        self.provjeri(self.client.post("/aktivacija/CAR234/grob/", {"naziv": ""}))
        self.client.post("/aktivacija/CAR234/grob/", PODACI_GROBA)
        self.provjeri(self.client.get("/aktivacija/CAR234/pokojnik/"))
        self.provjeri(
            self.client.post("/aktivacija/CAR234/pokojnik/", {"ime": "", "datum_smrti": "2999-01-01"})
        )
        self.client.post("/aktivacija/CAR234/pokojnik/", {"ime": "Marija", "prezime": "Probić"})
        self.provjeri(self.client.get("/aktivacija/CAR234/slike/"))
        self.provjeri(self.client.get("/aktivacija/CAR234/gotovo/"))


class VlasnickiDioTest(ProvjeraMixin, PrivremeniMediji, TestCase):
    def setUp(self):
        super().setUp()
        self.grob, self.pokojnik, self.ana = napravi_grob("VLS234", "ana@example.com")
        self.drugi = Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Medić", redoslijed=2)
        Srodnik.objects.create(pokojnik=self.pokojnik, vrsta_srodstva="suprug", povezani_pokojnik=self.drugi)
        Srodnik.objects.create(pokojnik=self.pokojnik, vrsta_srodstva="sin", ime_i_prezime="Ivo Medić")
        self.slika = Medij.objects.create(
            pokojnik=self.pokojnik, vrsta="slika", status="gotov", opis="Na moru", redoslijed=1,
            slicica=default_storage.save("grobovi/s.webp", ContentFile(b"y")),
        )
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="video", status="u_obradi", redoslijed=2)
        Medij.objects.create(pokojnik=self.pokojnik, vrsta="slika", status="greska", poruka_greske="Oštećena.")
        PorukaSjecanja.objects.create(pokojnik=self.pokojnik, ime_autora="Ivan", tekst="Hvala.", status="na_cekanju")
        PorukaSjecanja.objects.create(pokojnik=self.drugi, ime_autora="Eva", tekst="Sjećam se.", status="odobrena")
        ZahtjevZaPristup.objects.create(grob=self.grob, ime="Petra", email="petra@example.com", poruka="Unuka sam.")
        ZahtjevZaPristup.objects.create(grob=self.grob, ime="Luka", email="luka@example.com", status="odbijen")
        self.client.force_login(self.ana)

    def test_prijava(self):
        self.client.logout()
        self.provjeri(self.client.get("/vlasnik/prijava/"))
        odgovor = self.provjeri(self.client.post("/vlasnik/prijava/", {"email": "nije-adresa"}))
        self.assertContains(odgovor, 'aria-invalid="true"')
        self.provjeri(self.client.get("/vlasnik/prijava/poslano/"))
        self.provjeri(self.client.get("/vlasnik/potvrda/?sesame=neispravan"))
        self.provjeri(self.client.post("/vlasnik/potvrda/", {"sesame": "neispravan"}))

    def test_stranice_s_podacima(self):
        p = self.pokojnik.pk
        for adresa in (
            "/vlasnik/",
            "/vlasnik/VLS234/",
            "/vlasnik/VLS234/pokojnik/novi/",
            f"/vlasnik/VLS234/pokojnik/{p}/",
            f"/vlasnik/VLS234/pokojnik/{p}/obrisi/",
            f"/vlasnik/VLS234/pokojnik/{p}/mediji/",
            f"/vlasnik/VLS234/mediji/{self.slika.pk}/obrisi/",
            "/vlasnik/VLS234/postavke/",
            "/vlasnik/VLS234/zahtjevi/",
            "/vlasnik/VLS234/knjiga/",
        ):
            with self.subTest(adresa=adresa):
                self.provjeri(self.client.get(adresa))

    def test_greske_u_formama(self):
        p = self.pokojnik.pk
        odgovor = self.provjeri(self.client.post(f"/vlasnik/VLS234/pokojnik/{p}/", {"ime": ""}), status=400)
        self.assertContains(odgovor, 'aria-invalid="true"', status_code=400)
        self.provjeri(self.client.post("/vlasnik/VLS234/pokojnik/novi/", {"ime": ""}), status=400)
        self.provjeri(self.client.post(f"/vlasnik/VLS234/pokojnik/{p}/obrisi/", {"potvrda_ime": "x"}), status=400)
        self.provjeri(self.client.post("/vlasnik/VLS234/postavke/naziv/", {"naziv": ""}), status=400)
        self.provjeri(self.client.post("/vlasnik/VLS234/postavke/lozinka/", {"lozinka": "a"}), status=400)
        self.provjeri(
            self.client.post(f"/vlasnik/VLS234/pokojnik/{p}/srodnik/novi/", {"vrsta_osobe": "ziva"}),
            status=400,
        )
        self.provjeri(
            self.client.post(f"/vlasnik/VLS234/pokojnik/{p}/srodnik/novi/", {"vrsta_osobe": "ziva"}, headers=HTMX),
            cijela_stranica=False,
        )
        self.provjeri(
            self.client.post("/vlasnik/VLS234/postavke/javni-prikaz/", {"javni_prikaz": "da"}, headers=HTMX),
            cijela_stranica=False,
        )

    def test_prazna_stanja(self):
        Medij.objects.all().delete()
        PorukaSjecanja.objects.all().delete()
        ZahtjevZaPristup.objects.all().delete()
        Pokojnik.objects.all().delete()
        for adresa in ("/vlasnik/VLS234/", "/vlasnik/VLS234/zahtjevi/", "/vlasnik/VLS234/knjiga/"):
            with self.subTest(adresa=adresa):
                self.provjeri(self.client.get(adresa))
        novi = Korisnik.objects.create(username="bez@example.com", email="bez@example.com")
        self.client.force_login(novi)
        self.provjeri(self.client.get("/vlasnik/"))


class PartnerTest(ProvjeraMixin, TestCase):
    def setUp(self):
        self.grob, _, _ = napravi_grob("PRT234", "ana@example.com")
        self.grob.plocica.aktivirana_u = timezone.now()
        self.grob.plocica.save()
        self.korisnik = Korisnik.objects.create(
            username="uprava@example.com", email="uprava@example.com", partner=self.grob.partner
        )
        self.client.force_login(self.korisnik)

    def test_pregled_i_izvjestaj(self):
        sada = timezone.localtime()
        odgovor = self.provjeri(self.client.get("/partner/"))
        self.assertContains(odgovor, 'scope="col"')
        self.provjeri(self.client.get(f"/partner/izvjestaj/{sada.year}/{sada.month}/"))
        self.provjeri(self.client.get("/partner/izvjestaj/2021/1/"))  # mjesec bez aktivacija


@override_settings(DEMO_ULAZ=True)
class DemoTest(ProvjeraMixin, TestCase):
    def test_ulaz_bez_pripremljenog_demoa(self):
        self.provjeri(self.client.get("/demo/"))
