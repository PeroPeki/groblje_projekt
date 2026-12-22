"""Izvoz groba u ZIP na ovom računalu (P-36). Logika je u jezgra/izvoz.py."""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from jezgra.izvoz import napravi_zip
from jezgra.models import Grob


class Command(BaseCommand):
    help = (
        "Sprema ZIP s podacima, obrađenim medijima i index.html stranicom groba "
        "(otvara se bez interneta). Bez hasha lozinke, oznake grobnog mjesta i e-mailova."
    )

    def add_arguments(self, parser):
        parser.add_argument("kod", help="Kod pločice, npr. K7M4QX.")
        parser.add_argument(
            "--izlaz", help="Putanja ZIP-a. Zadano: izvoz-<KOD>.zip u trenutnoj mapi."
        )
        parser.add_argument("--prepisi", action="store_true", help="Prepiši postojeću datoteku.")

    def handle(self, *args, kod, izlaz=None, prepisi=False, **options):
        kod = kod.strip().upper()
        grob = Grob.objects.select_related("plocica", "partner").filter(plocica__kod=kod).first()
        if grob is None:
            raise CommandError(f"Grob s kodom {kod} ne postoji.")
        putanja = Path(izlaz or f"izvoz-{kod}.zip")
        if putanja.exists() and not prepisi:
            raise CommandError(f"{putanja} već postoji. Dodaj --prepisi ili odaberi drugu putanju.")
        privremena = putanja.with_name(putanja.name + ".dio")
        try:
            with open(privremena, "wb") as datoteka:
                napravi_zip(grob, datoteka)
            privremena.replace(putanja)  # pola napisan ZIP nikad ne ostaje pod pravim imenom
        finally:
            privremena.unlink(missing_ok=True)
        velicina = putanja.stat().st_size
        self.stdout.write(self.style.SUCCESS(f"Izvoz groba {kod} spremljen u {putanja} ({velicina} B)."))
