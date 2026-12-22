"""Izvoz groba u ZIP (P-36): podaci.json, obrađeni mediji i index.html bez interneta.

Izvoz služi obitelji (gašenje servisa, odluka 12) i za GDPR zahtjeve. Sadrži ono
što na profilu vidi posjetitelj s lozinkom. Nikad ne sadrži hash lozinke, oznaku
grobnog mjesta, e-mailove (kontakta, posjetitelja, prijavitelja), napomenu
administratora, skrivene ili neobrađene medije, neodobrene ili skrivene poruke
ni živuće srodnike bez pristanka.

Gotov ZIP sprema se kroz default_storage pod izvozi/ (lokalno media/, inače R2).
Administrator ga preuzima potpisanim linkom koji vrijedi 24 sata, a dnevni
raspored briše izvoze starije od 7 dana.
"""

import json
import logging
import secrets
import shutil
import tempfile
import zipfile
from datetime import timedelta
from pathlib import PurePosixPath

from django.conf import settings
from django.core import signing
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.serializers.json import DjangoJSONEncoder
from django.http import FileResponse, Http404
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from knjiga.prikaz import odobrene_poruke
from mediji import pohrana
from mediji.models import Medij
from mediji.prikaz import vidljivi

from .models import IzvozGroba, Plocica

log = logging.getLogger(__name__)

MAPA = "izvozi/"
ROK_LINKA = timedelta(hours=24)
CUVANJE = timedelta(days=7)
SOL_LINKA = "jezgra.izvoz"


# --- Sadržaj ZIP-a ------------------------------------------------------------------


def _srodnici(pokojnik, oznake: dict) -> list[dict]:
    """Isto pravilo kao na profilu (pristup.views.srodnici_za_prikaz), ali s
    poveznicom unutar index.html umjesto adrese na našem poslužitelju."""
    srodnici = []
    for srodnik in pokojnik.srodnici.select_related("povezani_pokojnik__grob__plocica"):
        povezani = srodnik.povezani_pokojnik
        if povezani is not None:
            if povezani.grob.plocica.status != Plocica.Status.AKTIVIRANA:
                continue
            ime, oznaka = str(povezani), oznake.get(povezani.pk)
        elif srodnik.pristanak_na_prikaz:
            ime, oznaka = srodnik.ime_i_prezime, None
        else:
            continue  # živuća osoba bez pristanka ne ide ni u izvoz (odluka 3a)
        srodnici.append({"srodstvo": srodnik.get_vrsta_srodstva_display(), "ime": ime, "oznaka": oznaka})
    return srodnici


def _dodaj_datoteku(arhiva: zipfile.ZipFile, ime: str) -> str | None:
    """Kopira obrađenu datoteku iz pohrane u mediji/. Ne učitava je cijelu u memoriju.

    Mediji su već sažeti (WebP, MP4), pa se spremaju bez ponovnog sažimanja.
    """
    if not ime or not ime.startswith("grobovi/"):
        return None
    putanja = f"mediji/{PurePosixPath(ime).name}"  # naše UUID ime, bez naziva od korisnika
    zapis = zipfile.ZipInfo(putanja, date_time=timezone.localtime().timetuple()[:6])
    zapis.compress_type = zipfile.ZIP_STORED
    try:
        with default_storage.open(ime, "rb") as izvor, arhiva.open(zapis, "w", force_zip64=True) as cilj:
            shutil.copyfileobj(izvor, cilj, 1024 * 1024)
    except FileNotFoundError:
        log.warning("Izvoz: datoteka %s ne postoji u pohrani, preskačem je.", ime)
        return None
    return putanja


def _medij(arhiva, medij) -> dict | None:
    putanja = _dodaj_datoteku(arhiva, medij.datoteka.name)
    if putanja is None:
        return None
    return {
        "vrsta": medij.vrsta,
        "datoteka": putanja,
        "opis": medij.opis,
        "sirina": medij.sirina,
        "visina": medij.visina,
        "trajanje_sekundi": medij.trajanje_sekundi,
    }


def podaci_i_mediji(grob, arhiva: zipfile.ZipFile) -> dict:
    """Upisuje medije u arhivu i vraća podatke groba za podaci.json i index.html."""
    pokojnici = list(grob.pokojnici.all())
    oznake = {p.pk: f"pokojnik-{i}" for i, p in enumerate(pokojnici, 1)}
    podaci_pokojnika = []
    for pokojnik in pokojnici:
        mediji, profilna = [], None
        for medij in vidljivi(pokojnik):
            podaci = _medij(arhiva, medij)
            if podaci is None:
                continue
            mediji.append(podaci)
            if medij.pk == pokojnik.profilna_slika_id and medij.vrsta == Medij.Vrsta.SLIKA:
                profilna = podaci["datoteka"]
        podaci_pokojnika.append(
            {
                "oznaka": oznake[pokojnik.pk],
                "ime": pokojnik.ime,
                "prezime": pokojnik.prezime,
                "datum_rodjenja": pokojnik.datum_rodjenja,
                "datum_smrti": pokojnik.datum_smrti,
                "biografija": pokojnik.biografija,
                "profilna_slika": profilna,
                "srodnici": _srodnici(pokojnik, oznake),
                "slike": [m for m in mediji if m["vrsta"] == Medij.Vrsta.SLIKA],
                "videi": [m for m in mediji if m["vrsta"] == Medij.Vrsta.VIDEO],
                # Bez e-mailova: poruka ih ni nema, a ovdje se navode samo ova polja.
                "poruke": [
                    {"ime_autora": p.ime_autora, "tekst": p.tekst, "stvoreno": p.stvoreno}
                    for p in odobrene_poruke(pokojnik)
                ],
            }
        )
    return {
        "izvezeno": timezone.now(),
        "grob": {
            "kod": grob.plocica.kod,
            "naziv": grob.naziv,
            "vlasnik": grob.vlasnik_ime,
            "partner": grob.partner.naziv,
            "aktivirano": grob.plocica.aktivirana_u,
        },
        "pokojnici": podaci_pokojnika,
    }


def napravi_zip(grob, izlaz) -> None:
    """Piše ZIP u otvorenu binarnu datoteku `izlaz` (može biti i privremena)."""
    with translation.override(settings.LANGUAGE_CODE), zipfile.ZipFile(izlaz, "w", zipfile.ZIP_DEFLATED) as arhiva:
        podaci = podaci_i_mediji(grob, arhiva)
        arhiva.writestr(
            "podaci.json", json.dumps(podaci, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2)
        )
        # Zadano escapiranje predloška: korisnički tekst nikad ne ide kroz |safe.
        arhiva.writestr("index.html", render_to_string("izvoz/index.html", podaci))


# --- Izvoz kao pozadinski zadatak ------------------------------------------------------


def ime_datoteke(grob) -> str:
    # Slučajni nastavak: ključ se ne može pogoditi ni kad se zna kod i vrijeme.
    vrijeme = timezone.localtime().strftime("%Y%m%d-%H%M")
    return f"{MAPA}{grob.plocica.kod}-{vrijeme}-{secrets.token_hex(8)}.zip"


def izradi_izvoz(izvoz_id) -> str:
    """Izvodi ga jezgra.zadaci.izvezi. Greška se bilježi na izvozu i ne ruši radni proces."""
    izvoz = (
        IzvozGroba.objects.select_related("grob__plocica", "grob__partner")
        .filter(pk=izvoz_id, status=IzvozGroba.Status.U_IZRADI)
        .first()
    )
    if izvoz is None:
        return "preskočeno"
    try:
        with tempfile.TemporaryFile() as privremena:
            napravi_zip(izvoz.grob, privremena)
            velicina = privremena.seek(0, 2)
            privremena.seek(0)
            ime = default_storage.save(ime_datoteke(izvoz.grob), File(privremena))
    except Exception:
        log.exception("Izvoz %s nije uspio.", izvoz_id)
        IzvozGroba.objects.filter(pk=izvoz.pk).update(
            status=IzvozGroba.Status.GRESKA,
            poruka_greske=_("Izvoz nije uspio. Pokušajte ponovno."),
            zavrseno=timezone.now(),
        )
        return "greška"
    IzvozGroba.objects.filter(pk=izvoz.pk).update(
        status=IzvozGroba.Status.GOTOV, datoteka=ime, velicina_bajtova=velicina, zavrseno=timezone.now()
    )
    return "gotovo"


def obrisi_stare(sada=None) -> int:
    """Briše izvoze starije od 7 dana i vraća broj obrisanih datoteka.

    Osim zapisa provjerava i samu mapu izvozi/: datoteka ostaje bez zapisa kad se
    obriše grob (zapis se briše kaskadno).
    """
    granica = (sada or timezone.now()) - CUVANJE
    obrisane = set()
    for izvoz in IzvozGroba.objects.filter(stvoreno__lt=granica):
        if izvoz.datoteka:
            default_storage.delete(izvoz.datoteka)
            obrisane.add(izvoz.datoteka)
        izvoz.delete()
    try:
        _mape, datoteke = default_storage.listdir(MAPA)
    except FileNotFoundError:
        datoteke = []
    for naziv in datoteke:
        ime = f"{MAPA}{naziv}"
        if default_storage.get_modified_time(ime) < granica:
            default_storage.delete(ime)
            obrisane.add(ime)
    return len(obrisane)


# --- Potpisani link za preuzimanje -------------------------------------------------------


def potpisani_link(ime: str) -> str:
    """Link koji vrijedi 24 sata. Uz R2 potpisuje ga R2 (kao mediji.pohrana), a
    lokalno naš potpis prema pogledu `preuzmi` (radi samo uz DEBUG=True)."""
    if pohrana.koristi_r2():
        return pohrana.r2_klijent().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.R2_BUCKET,
                "Key": ime,
                "ResponseContentDisposition": f'attachment; filename="{PurePosixPath(ime).name}"',
            },
            ExpiresIn=int(ROK_LINKA.total_seconds()),
        )
    potpis = signing.TimestampSigner(salt=SOL_LINKA).sign_object(ime, compress=True)
    return reverse("preuzmi_izvoz", kwargs={"potpis": potpis})


@require_GET
def preuzmi(request, potpis):
    """Zamjena za potpisani R2 link u razvoju: provjerava potpis i rok (24 sata)."""
    if not pohrana.lokalni_pogledi_dopusteni():
        raise Http404
    try:
        ime = signing.TimestampSigner(salt=SOL_LINKA).unsign_object(potpis, max_age=ROK_LINKA)
    except signing.BadSignature:  # uključuje i SignatureExpired
        raise Http404 from None
    if not isinstance(ime, str) or not ime.startswith(MAPA) or not default_storage.exists(ime):
        raise Http404
    return FileResponse(
        default_storage.open(ime, "rb"),
        as_attachment=True,
        filename=PurePosixPath(ime).name,
        content_type="application/zip",
    )
