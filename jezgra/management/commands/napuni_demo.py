"""Demo podaci za predstavljanje aplikacije (P-40). Logika je u jezgra/demo.py."""

import csv
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from jezgra import demo
from jezgra.lozinke import provjeri_lozinku_groba
from mediji.kvote import GreskaUploada

STUPCI = ["vrsta", "naziv", "kod", "link", "lozinka", "aktivacijski_kod"]


class Command(BaseCommand):
    help = (
        "Stvara izmišljeni demo (partner, serija DEMO-01, grobovi sa slikama, videom i porukama) "
        "i ispisuje kodove, lozinku i aktivacijske kodove. Ponovno pokretanje briše samo stari "
        "demo i stvara ga iznova, s istim kodovima pločica."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--da-sigurno",
            action="store_true",
            help="Dopusti rad uz DEBUG=False (npr. na javnom demo poslužitelju).",
        )
        parser.add_argument(
            "--lozinka",
            help="Lozinka svih demo grobova. Bez nje svaki put nastaje nova slučajna lozinka.",
        )
        parser.add_argument(
            "--csv",
            default=str(demo.MAPA_DEMO / "demo_pristup.csv"),
            help="Kamo spremiti tablicu s kodovima (zadano demo/demo_pristup.csv, nije u Gitu).",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["da_sigurno"]:
            # Zaštita od slučajnog pokretanja na produkciji s pravim podacima.
            raise CommandError(
                "DEBUG je isključen. Ako je ovo stvarno demo poslužitelj, pokreni naredbu sa --da-sigurno."
            )
        if options["lozinka"]:
            try:
                provjeri_lozinku_groba(options["lozinka"])
            except ValidationError as greska:
                raise CommandError(" ".join(greska.messages)) from greska

        self.stdout.write("Stvaram demo (obrada slika i videa traje nekoliko sekundi)...")
        try:
            rezultat = demo.napuni(lozinka=options["lozinka"])
        except (demo.GreskaDemo, GreskaUploada) as greska:
            raise CommandError(str(greska)) from greska

        self.ispisi(rezultat.retci)
        putanja = Path(options["csv"])
        try:
            putanja.parent.mkdir(parents=True, exist_ok=True)
            with open(putanja, "w", newline="", encoding="utf-8") as datoteka:
                pisac = csv.writer(datoteka)
                pisac.writerow(STUPCI)
                for redak in rezultat.retci:
                    pisac.writerow([getattr(redak, stupac) for stupac in STUPCI])
        except OSError as greska:
            # U Docker slici mapa aplikacije nije zapisiva; demo je već stvoren i tablica ispisana.
            self.stderr.write(
                self.style.WARNING(f"Tablicu nije moguće spremiti u {putanja} ({greska.strerror}). Gore je ispisana.")
            )
            putanja = None
        spremljeno = f" Tablica je spremljena u {putanja}." if putanja else ""
        self.stdout.write(
            self.style.SUCCESS(f"\nDemo je spreman ({rezultat.medija} medija obrađeno).{spremljeno}")
        )
        self.stdout.write("Prijava vlasnika i partnera: upiši e-mail na stranici prijave; link stiže e-mailom.")

    def ispisi(self, retci):
        naslovi = ["Vrsta", "Naziv / e-mail", "Kod", "Link", "Lozinka", "Aktivacijski kod"]
        tablica = [naslovi] + [[getattr(r, s) for s in STUPCI] for r in retci]
        sirine = [max(len(red[i]) for red in tablica) for i in range(len(naslovi))]
        self.stdout.write("")
        for broj, red in enumerate(tablica):
            self.stdout.write("  ".join(polje.ljust(sirine[i]) for i, polje in enumerate(red)).rstrip())
            if broj == 0:
                self.stdout.write("  ".join("-" * s for s in sirine))
