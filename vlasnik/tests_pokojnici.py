"""Testovi vlasničkog dijela: pokojnici i srodnici (P-22)."""

from jezgra.models import Pokojnik, Srodnik

from .tests import VlasnickiDioBaza, napravi_grob

HTMX = {"HTTP_HX_REQUEST": "true"}


class PokojniciTest(VlasnickiDioBaza):
    def test_stranica_groba_prikazuje_pokojnike_i_samo_vlastite_podatke(self):
        odgovor = self.client.get("/vlasnik/K7M4QX/")
        self.assertContains(odgovor, "Marija Probić")
        self.assertContains(odgovor, "/vlasnik/K7M4QX/pokojnik/novi/")
        self.assertNotContains(odgovor, "Ivan Primjerić")

    def test_drugi_pokojnik_pretvara_stranicu_groba_u_popis(self):
        # Prije: grob s jednim pokojnikom odmah otvara profil.
        self.assertEqual(self.client.get("/g/K7M4QX/").status_code, 302)

        odgovor = self.client.post(
            "/vlasnik/K7M4QX/pokojnik/novi/",
            {"ime": "Josip", "prezime": "Probić", "datum_smrti": "2020-11-05"},
        )
        josip = Pokojnik.objects.get(ime="Josip")
        self.assertRedirects(odgovor, f"/vlasnik/K7M4QX/pokojnik/{josip.pk}/")
        self.assertEqual(josip.grob, self.grob)
        self.assertGreater(josip.redoslijed, self.pokojnik.redoslijed)

        javno = self.client_class()  # posjetitelj koji zna lozinku
        javno.post("/g/K7M4QX/", {"lozinka": "stara-lozinka"})
        stranica = javno.get("/g/K7M4QX/")
        self.assertEqual(stranica.status_code, 200)
        self.assertContains(stranica, "Marija Probić")
        self.assertContains(stranica, "Josip Probić")

    def test_neispravan_pokojnik_se_ne_sprema(self):
        odgovor = self.client.post(
            "/vlasnik/K7M4QX/pokojnik/novi/",
            {"ime": "Josip", "prezime": "", "datum_rodjenja": "2000-01-01", "datum_smrti": "1999-01-01"},
        )
        self.assertEqual(odgovor.status_code, 400)
        self.assertContains(odgovor, "Datum smrti ne može biti prije datuma rođenja.", status_code=400)
        self.assertFalse(Pokojnik.objects.filter(ime="Josip").exists())

    def test_uredjivanje_pokojnika(self):
        adresa = f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/"
        self.assertContains(self.client.get(adresa), "Marija Probić")
        odgovor = self.client.post(adresa, {"ime": "Marija", "prezime": "Probić", "biografija": "Učiteljica."})
        self.assertRedirects(odgovor, adresa)
        self.pokojnik.refresh_from_db()
        self.assertEqual(self.pokojnik.biografija, "Učiteljica.")

    def test_neuspjelo_uredjivanje_ostavlja_spremljeno_ime_u_naslovu(self):
        adresa = f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/"
        odgovor = self.client.post(adresa, {"ime": "", "prezime": "Novo"})
        self.assertEqual(odgovor.status_code, 400)
        self.assertContains(odgovor, "<title>Marija Probić</title>", status_code=400)
        self.pokojnik.refresh_from_db()
        self.assertEqual(self.pokojnik.prezime, "Probić")

    # --- brisanje ------------------------------------------------------------

    def test_brisanje_trazi_upis_imena(self):
        adresa = f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/obrisi/"
        self.assertContains(self.client.get(adresa), "upišite ime pokojnika")
        odgovor = self.client.post(adresa, {"potvrda_ime": "Marija"})
        self.assertContains(odgovor, "Ništa nije obrisano", status_code=400)
        self.assertTrue(Pokojnik.objects.filter(pk=self.pokojnik.pk).exists())

    def test_brisanje_s_tocnim_imenom_bez_obzira_na_velika_slova_i_razmake(self):
        drugi = Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Probić")
        veza = Srodnik.objects.create(pokojnik=drugi, vrsta_srodstva="supruga", povezani_pokojnik=self.pokojnik)
        odgovor = self.client.post(
            f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/obrisi/", {"potvrda_ime": "  marija   PROBIĆ "}
        )
        self.assertRedirects(odgovor, "/vlasnik/K7M4QX/")
        self.assertFalse(Pokojnik.objects.filter(pk=self.pokojnik.pk).exists())
        # Veza na obrisanog pokojnika nestaje i s drugih profila.
        self.assertFalse(Srodnik.objects.filter(pk=veza.pk).exists())
        self.assertTrue(Pokojnik.objects.filter(pk=drugi.pk).exists())

    # --- redoslijed ----------------------------------------------------------

    def poredak(self):
        return list(self.grob.pokojnici.values_list("ime", flat=True))

    def test_gore_i_dolje(self):
        Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Probić", redoslijed=5)
        Pokojnik.objects.create(grob=self.grob, ime="Ana", prezime="Probić", redoslijed=6)
        ana = Pokojnik.objects.get(ime="Ana")
        self.client.post(f"/vlasnik/K7M4QX/pokojnik/{ana.pk}/pomakni/", {"smjer": "gore"})
        self.assertEqual(self.poredak(), ["Marija", "Ana", "Josip"])
        self.client.post(f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/pomakni/", {"smjer": "dolje"})
        self.assertEqual(self.poredak(), ["Ana", "Marija", "Josip"])

    def test_prvi_ne_ide_gore_a_neispravan_smjer_ne_mijenja_poredak(self):
        Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Probić", redoslijed=5)
        for smjer in ("gore", "lijevo", ""):
            with self.subTest(smjer=smjer):
                self.client.post(f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/pomakni/", {"smjer": smjer})
                self.assertEqual(self.poredak(), ["Marija", "Josip"])

    def test_htmx_pomak_vraca_samo_popis_pokojnika(self):
        Pokojnik.objects.create(grob=self.grob, ime="Josip", prezime="Probić", redoslijed=5)
        odgovor = self.client.post(
            f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/pomakni/", {"smjer": "dolje"}, **HTMX
        )
        self.assertEqual(odgovor.status_code, 200)
        self.assertTemplateUsed(odgovor, "vlasnik/_pokojnici.html")
        self.assertTemplateNotUsed(odgovor, "base.html")
        self.assertContains(odgovor, 'id="pokojnici"')

    def test_obican_pomak_bez_htmx_a_vraca_na_grob(self):
        odgovor = self.client.post(f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/pomakni/", {"smjer": "dolje"})
        self.assertRedirects(odgovor, "/vlasnik/K7M4QX/")


class SrodniciTest(VlasnickiDioBaza):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.josip = Pokojnik.objects.create(grob=cls.grob, ime="Josip", prezime="Probić")
        # Ana je kontakt za prijavu i drugog groba, pa smije povezati i njegove pokojnike.
        cls.drugi_grob = napravi_grob("DR2GB3", cls.ana, naziv="Obitelj Horvat")
        cls.ivka = Pokojnik.objects.create(grob=cls.drugi_grob, ime="Ivka", prezime="Horvat")

    def adresa(self):
        return f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/srodnik/novi/"

    def zivuci(self, **podaci):
        return {"vrsta_srodstva": "unuka", "vrsta_osobe": "ziva", "ime_i_prezime": "Ana Probić", **podaci}

    def povezani(self, pokojnik, **podaci):
        return {"vrsta_srodstva": "suprug", "vrsta_osobe": "pokojnik", "povezani_pokojnik": pokojnik.pk, **podaci}

    def test_zivuci_srodnik_bez_pristanka_se_ne_sprema(self):
        for zaglavlja, status in (({}, 400), (HTMX, 200)):
            with self.subTest(htmx=bool(zaglavlja)):
                odgovor = self.client.post(self.adresa(), self.zivuci(), **zaglavlja)
                self.assertContains(odgovor, "samo ako je ona na to pristala", status_code=status)
        self.assertFalse(self.pokojnik.srodnici.exists())

    def test_zivuci_srodnik_s_pristankom_se_sprema_i_prikazuje_posjetiteljima(self):
        self.client.post(self.adresa(), self.zivuci(ime_i_prezime="  Ana \n Probić ", pristanak_na_prikaz="on"))
        srodnik = self.pokojnik.srodnici.get()
        self.assertEqual(srodnik.ime_i_prezime, "Ana Probić")
        self.assertTrue(srodnik.pristanak_na_prikaz)
        self.assertIsNone(srodnik.povezani_pokojnik)
        profil = self.client.get(f"/g/K7M4QX/{self.pokojnik.pk}/")
        self.assertContains(profil, "Ana Probić")

    def test_zivuci_srodnik_bez_imena_se_odbija(self):
        odgovor = self.client.post(self.adresa(), self.zivuci(ime_i_prezime="   ", pristanak_na_prikaz="on"))
        self.assertContains(odgovor, "Upišite ime i prezime.", status_code=400)
        self.assertFalse(self.pokojnik.srodnici.exists())

    def test_povezivanje_s_pokojnikom_iz_istog_groba(self):
        # Polja za živuću osobu se zanemaruju kad je odabran pokojnik.
        self.client.post(self.adresa(), self.povezani(self.josip, ime_i_prezime="Višak", pristanak_na_prikaz="on"))
        srodnik = self.pokojnik.srodnici.get()
        self.assertEqual(srodnik.povezani_pokojnik, self.josip)
        self.assertEqual(srodnik.ime_i_prezime, "")
        self.assertFalse(srodnik.pristanak_na_prikaz)

    def test_povezivanje_s_pokojnikom_iz_drugog_groba_istog_kontakta(self):
        self.client.post(self.adresa(), self.povezani(self.ivka, vrsta_srodstva="sestra"))
        self.assertEqual(self.pokojnik.srodnici.get().povezani_pokojnik, self.ivka)

    def test_izbornik_je_grupiran_po_grobovima_i_nema_tudjih_pokojnika(self):
        odgovor = self.client.get(f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/")
        self.assertContains(odgovor, '<optgroup label="U ovom grobu">')
        self.assertContains(odgovor, "Grob „Obitelj Horvat”")
        self.assertContains(odgovor, "Ivka Horvat")
        self.assertNotContains(odgovor, "Ivan Primjerić")
        # Pokojnik se ne nudi kao vlastiti srodnik.
        self.assertNotContains(odgovor, f'<option value="{self.pokojnik.pk}">')

    def test_tudji_pokojnik_sam_sebi_i_dvaput_isti_se_odbijaju(self):
        for pokojnik in (self.borisov_pokojnik, self.pokojnik):
            with self.subTest(pokojnik=str(pokojnik)):
                odgovor = self.client.post(self.adresa(), self.povezani(pokojnik))
                self.assertEqual(odgovor.status_code, 400)
        self.assertFalse(self.pokojnik.srodnici.exists())

        self.client.post(self.adresa(), self.povezani(self.josip))
        odgovor = self.client.post(self.adresa(), self.povezani(self.josip, vrsta_srodstva="brat"))
        self.assertContains(odgovor, "već upisana kao srodnik", status_code=400)
        self.assertEqual(self.pokojnik.srodnici.count(), 1)

    def test_bez_odabira_osobe_ili_pokojnika_nista_se_ne_sprema(self):
        for podaci in (
            {"vrsta_srodstva": "sin"},
            {"vrsta_srodstva": "sin", "vrsta_osobe": "pokojnik"},
            {"vrsta_srodstva": "nepoznato", "vrsta_osobe": "ziva", "ime_i_prezime": "X", "pristanak_na_prikaz": "on"},
        ):
            with self.subTest(podaci=podaci):
                self.assertEqual(self.client.post(self.adresa(), podaci).status_code, 400)
        self.assertFalse(self.pokojnik.srodnici.exists())

    def test_htmx_dodavanje_vraca_samo_odjeljak_obitelj(self):
        odgovor = self.client.post(self.adresa(), self.povezani(self.josip), **HTMX)
        self.assertEqual(odgovor.status_code, 200)
        self.assertTemplateUsed(odgovor, "vlasnik/_srodnici.html")
        self.assertTemplateNotUsed(odgovor, "base.html")
        self.assertContains(odgovor, 'id="srodnici"')
        self.assertContains(odgovor, "Josip Probić")

    def test_obicno_dodavanje_bez_htmx_a_vraca_na_stranicu_pokojnika(self):
        odgovor = self.client.post(self.adresa(), self.povezani(self.josip))
        self.assertRedirects(odgovor, f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/")

    def test_redoslijed_i_uklanjanje_srodnika(self):
        self.client.post(self.adresa(), self.povezani(self.josip))
        self.client.post(self.adresa(), self.zivuci(pristanak_na_prikaz="on"))
        josip, ana = self.pokojnik.srodnici.all()
        odgovor = self.client.post(f"/vlasnik/K7M4QX/srodnik/{ana.pk}/pomakni/", {"smjer": "gore"}, **HTMX)
        self.assertTemplateUsed(odgovor, "vlasnik/_srodnici.html")
        self.assertEqual(list(self.pokojnik.srodnici.all()), [ana, josip])

        self.client.post(f"/vlasnik/K7M4QX/srodnik/{ana.pk}/obrisi/")
        self.assertEqual(list(self.pokojnik.srodnici.all()), [josip])
        self.assertTrue(Pokojnik.objects.filter(pk=self.josip.pk).exists())  # briše se samo veza


class TudjiIdUVlastitomGrobuTest(VlasnickiDioBaza):
    """ID pokojnika ili srodnika iz tuđeg groba kroz kod VLASTITOG groba je 404."""

    def snimka(self):
        return (
            list(Pokojnik.objects.filter(grob=self.borisov_grob).values()),
            list(Srodnik.objects.filter(pokojnik__grob=self.borisov_grob).values()),
            list(Srodnik.objects.filter(pokojnik__grob=self.grob).values()),
        )

    def test_svaki_url_s_tudjim_id_em_vraca_404(self):
        p, s = self.borisov_pokojnik.pk, self.borisov_srodnik.pk
        urlovi = [
            ("get", f"/vlasnik/K7M4QX/pokojnik/{p}/", {}),
            ("post", f"/vlasnik/K7M4QX/pokojnik/{p}/", {"ime": "Uljez", "prezime": "Uljezić"}),
            ("get", f"/vlasnik/K7M4QX/pokojnik/{p}/obrisi/", {}),
            ("post", f"/vlasnik/K7M4QX/pokojnik/{p}/obrisi/", {"potvrda_ime": "Ivan Primjerić"}),
            ("post", f"/vlasnik/K7M4QX/pokojnik/{p}/pomakni/", {"smjer": "gore"}),
            (
                "post",
                f"/vlasnik/K7M4QX/pokojnik/{p}/srodnik/novi/",
                {"vrsta_srodstva": "sin", "vrsta_osobe": "ziva", "ime_i_prezime": "X", "pristanak_na_prikaz": "on"},
            ),
            ("post", f"/vlasnik/K7M4QX/srodnik/{s}/obrisi/", {}),
            ("post", f"/vlasnik/K7M4QX/srodnik/{s}/pomakni/", {"smjer": "gore"}),
        ]
        prije = self.snimka()
        for metoda, adresa, podaci in urlovi:
            for zaglavlja in ({}, HTMX):
                with self.subTest(adresa=adresa, metoda=metoda, htmx=bool(zaglavlja)):
                    odgovor = getattr(self.client, metoda)(adresa, podaci, **zaglavlja)
                    self.assertEqual(odgovor.status_code, 404)
        self.assertEqual(self.snimka(), prije)

    def test_tudji_pokojnik_se_ne_moze_povezati_kao_srodnik(self):
        odgovor = self.client.post(
            f"/vlasnik/K7M4QX/pokojnik/{self.pokojnik.pk}/srodnik/novi/",
            {"vrsta_srodstva": "brat", "vrsta_osobe": "pokojnik", "povezani_pokojnik": self.borisov_pokojnik.pk},
            **HTMX,
        )
        self.assertContains(odgovor, "Odaberite")  # poruka ModelChoiceFielda za nevaljani izbor
        self.assertFalse(self.pokojnik.srodnici.exists())
