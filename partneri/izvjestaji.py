"""Mjesečni izvještaj o aktivacijama po partneru (P-37). Koriste ga admin i pregled za partnera.

- Novac je uvijek Decimal i zaokružuje se na cent (ROUND_HALF_UP).
- Granice mjeseca računaju se u zoni Europe/Zagreb: aktivacija 31. u 23:30 po
  našem vremenu pripada tom mjesecu, iako je u UTC-u to već sljedeći dan.
- Pločica pripada partneru preko groba (Grob.partner), jer se partner pri
  aktivaciji kopira sa serije i obračun mora ostati isti i kad se serija
  naknadno ispravi (docs/modeli.md).
- Cijena je sa serije (OP-3): pilot serija 49 €, redovna 119 €.
"""

import csv
import io
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db.models import Count, Exists, OuterRef
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _

from jezgra.models import Plocica, Pokojnik

ZONA = ZoneInfo("Europe/Zagreb")
CENT = Decimal("0.01")
STO = Decimal("100")


def granice_mjeseca(godina: int, mjesec: int) -> tuple[datetime, datetime]:
    """[početak, kraj) mjeseca kao vremena sa zonom Europe/Zagreb."""
    pocetak = datetime(godina, mjesec, 1, tzinfo=ZONA)
    kraj = datetime(godina + mjesec // 12, mjesec % 12 + 1, 1, tzinfo=ZONA)
    return pocetak, kraj


def trenutni_mjesec() -> tuple[int, int]:
    sada = timezone.now().astimezone(ZONA)
    return sada.year, sada.month


def prosli_mjesec() -> tuple[int, int]:
    godina, mjesec = trenutni_mjesec()
    return (godina - 1, 12) if mjesec == 1 else (godina, mjesec - 1)


def aktivirane_plocice(partner, godina: int, mjesec: int):
    pocetak, kraj = granice_mjeseca(godina, mjesec)
    return (
        Plocica.objects.filter(
            grob__partner=partner,
            status=Plocica.Status.AKTIVIRANA,
            aktivirana_u__gte=pocetak,
            aktivirana_u__lt=kraj,
        )
        .select_related("serija", "grob")
        .order_by("aktivirana_u", "pk")
    )


def dodatni_pokojnici(partner, godina: int, mjesec: int) -> int:
    """Pokojnici dodani u tom mjesecu u grob koji već ima ranijeg pokojnika (OP-2).

    „Prvi” pokojnik u grobu je onaj s najmanjim ID-em. Ako vlasnik obriše prvog
    pokojnika, sljedeći postaje prvi; to je u MVP-u prihvatljivo.
    """
    pocetak, kraj = granice_mjeseca(godina, mjesec)
    raniji = Pokojnik.objects.filter(grob=OuterRef("grob"), pk__lt=OuterRef("pk"))
    return (
        Pokojnik.objects.filter(grob__partner=partner, stvoreno__gte=pocetak, stvoreno__lt=kraj)
        .filter(Exists(raniji))
        .count()
    )


def udio_partnera(ukupno: Decimal, postotak: Decimal) -> Decimal:
    return (ukupno * postotak / STO).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class MjesecniIzvjestaj:
    partner: object
    godina: int
    mjesec: int
    aktivirane: list
    ukupno: Decimal
    udio_partnera: Decimal
    nama: Decimal
    dodatni_pokojnici: int

    @property
    def broj(self) -> int:
        return len(self.aktivirane)

    @property
    def postotak(self) -> Decimal:
        return self.partner.postotak_provizije

    @property
    def pocetak(self) -> datetime:
        return granice_mjeseca(self.godina, self.mjesec)[0]


def mjesecni_izvjestaj(partner, godina: int, mjesec: int) -> MjesecniIzvjestaj:
    aktivirane = list(aktivirane_plocice(partner, godina, mjesec))
    ukupno = sum((p.serija.maloprodajna_cijena for p in aktivirane), Decimal("0.00"))
    udio = udio_partnera(ukupno, partner.postotak_provizije)
    return MjesecniIzvjestaj(
        partner=partner,
        godina=godina,
        mjesec=mjesec,
        aktivirane=aktivirane,
        ukupno=ukupno,
        udio_partnera=udio,
        nama=ukupno - udio,
        dodatni_pokojnici=dodatni_pokojnici(partner, godina, mjesec),
    )


def aktivacije_po_mjesecima(partner, broj_mjeseci: int = 12) -> list[dict]:
    """Broj aktivacija za zadnjih `broj_mjeseci` mjeseci (od najnovijeg), i za mjesece bez aktivacija.

    Jedan upit s grupiranjem po mjesecu u zagrebačkoj zoni, pa se brojevi
    slažu s mjesečnim izvještajem.
    """
    godina, mjesec = trenutni_mjesec()
    mjeseci = []
    for _ in range(broj_mjeseci):
        mjeseci.append((godina, mjesec))
        godina, mjesec = (godina - 1, 12) if mjesec == 1 else (godina, mjesec - 1)
    najstariji = granice_mjeseca(*mjeseci[-1])[0]
    redovi = (
        Plocica.objects.filter(
            grob__partner=partner, status=Plocica.Status.AKTIVIRANA, aktivirana_u__gte=najstariji
        )
        .annotate(mjesec=TruncMonth("aktivirana_u", tzinfo=ZONA))
        .values("mjesec")
        .annotate(broj=Count("pk"))
        .order_by()
    )
    brojevi = {}
    for red in redovi:
        lokalno = red["mjesec"].astimezone(ZONA)
        brojevi[(lokalno.year, lokalno.month)] = red["broj"]
    return [
        {
            "godina": g,
            "mjesec": m,
            "pocetak": granice_mjeseca(g, m)[0],
            "broj": brojevi.get((g, m), 0),
        }
        for g, m in mjeseci
    ]


# --- CSV ------------------------------------------------------------------------

OPASNI_POCECI = ("=", "+", "-", "@", "\t", "\r")


def _celija(vrijednost) -> str:
    """Tekst za CSV koji Excel neće izvršiti kao formulu.

    Naziv groba upisuje obitelj, pa bi „=HYPERLINK(...)” postao formula kod
    uprave groblja (CSV injection). Apostrof ispred Excel prikazuje kao tekst.
    """
    tekst = str(vrijednost)
    return "'" + tekst if tekst.startswith(OPASNI_POCECI) else tekst


def _iznos(iznos: Decimal) -> str:
    # Hrvatski Excel očekuje decimalni zarez (i zato točku-zarez kao razdjelnik).
    return f"{iznos.quantize(CENT):.2f}".replace(".", ",")


def csv_odgovor(izvjestaj: MjesecniIzvjestaj) -> HttpResponse:
    """CSV u UTF-8 s BOM-om (utf-8-sig), da Excel ispravno prikaže dijakritike."""
    izlaz = io.StringIO()
    pisac = csv.writer(izlaz, delimiter=";", lineterminator="\r\n")
    pisac.writerow(
        [
            _("Kod pločice"),
            _("Serija"),
            _("Datum aktivacije"),
            _("Naziv groba"),
            _("Oznaka grobnog mjesta"),
            _("Maloprodajna cijena (€)"),
        ]
    )
    for plocica in izvjestaj.aktivirane:
        pisac.writerow(
            [
                _celija(plocica.kod),
                _celija(plocica.serija.oznaka),
                plocica.aktivirana_u.astimezone(ZONA).strftime("%d.%m.%Y. %H:%M"),
                _celija(plocica.grob.naziv),
                _celija(plocica.grob.oznaka_grobnog_mjesta),
                _iznos(plocica.serija.maloprodajna_cijena),
            ]
        )
    pisac.writerow([])
    pisac.writerow([_("Broj aktiviranih pločica"), izvjestaj.broj])
    pisac.writerow([_("Ukupno (€)"), _iznos(izvjestaj.ukupno)])
    pisac.writerow([_("Postotak partnera"), _iznos(izvjestaj.postotak)])
    pisac.writerow([_("Udio partnera (€)"), _iznos(izvjestaj.udio_partnera)])
    pisac.writerow([_("Naš dio (€)"), _iznos(izvjestaj.nama)])
    pisac.writerow([_("Dodatni pokojnici u postojećim grobovima"), izvjestaj.dodatni_pokojnici])

    odgovor = HttpResponse(izlaz.getvalue().encode("utf-8-sig"), content_type="text/csv; charset=utf-8")
    naziv = f"izvjestaj-{izvjestaj.partner.pk}-{izvjestaj.godina}-{izvjestaj.mjesec:02d}.csv"
    odgovor["Content-Disposition"] = f'attachment; filename="{naziv}"'
    return odgovor
