"""Gdje stoje datoteke medija i kako se do njih dolazi (P-26, P-28).

Mediji su privatni (odluka 5). Na hostingu su u Cloudflare R2 spremniku bez
javnog pristupa, a preglednik ih dobiva samo potpisanim linkom koji vrijedi
MEDIJI_LINK_SEKUNDI. Upload ide izravno u R2 potpisanim PUT linkom.

Bez R2_BUCKET (lokalni razvoj, testovi) datoteke su u mapi media/. I tada se
prikazuju samo potpisanim, vremenski ograničenim linkovima, ali prema našem
pogledu (mediji.views.lokalna_datoteka), a lokalni prijem uploada zamjenjuje
R2. Oba lokalna pogleda rade samo uz DEBUG=True.
"""

import uuid

from django.conf import settings
from django.core import signing
from django.core.files.storage import FileSystemStorage, default_storage
from django.urls import reverse

SOL_PRIKAZ = "mediji.lokalni-prikaz"
SOL_PRIJEM = "mediji.lokalni-prijem"


def koristi_r2() -> bool:
    return bool(settings.R2_BUCKET)


def lokalni_pogledi_dopusteni() -> bool:
    """Lokalni prijem i prikaz postoje samo u razvoju, nikad uz R2 ni na hostingu."""
    return settings.DEBUG and not koristi_r2()


def r2_klijent():
    """boto3 klijent za R2. Samo potpisuje linkove i čita veličinu objekta."""
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=settings.R2_ENDPOINT,
        aws_access_key_id=settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
        region_name="auto",
        config=Config(
            signature_version="s3v4",
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


# --- Ključevi (putanje) ---------------------------------------------------------
# Ključ nikad ne sadrži ime pokojnika ni naziv datoteke od korisnika.


def kljuc_izvornika(grob_id: int) -> str:
    return f"ulaz/{grob_id}/{uuid.uuid4().hex}"


def putanja_medija(medij, naziv: str) -> str:
    """upload_to za obrađene datoteke: grobovi/<grob_id>/<uuid>.<ext>.

    Naziv dolazi iz naše obrade (npr. "slika.webp"), pa se iz njega uzima samo
    nastavak, i to samo ako je jedan od poznatih.
    """
    nastavak = naziv.rsplit(".", 1)[-1].lower() if "." in naziv else ""
    if nastavak not in {"webp", "mp4", "jpg"}:
        nastavak = "bin"
    return f"grobovi/{medij.pokojnik.grob_id}/{uuid.uuid4().hex}.{nastavak}"


# --- Lokalna pohrana -------------------------------------------------------------


class LokalnaPohrana(FileSystemStorage):
    """Mapa media/, ali bez javnog MEDIA_URL-a: svaki link je potpisan i istječe."""

    def url(self, name):
        potpis = signing.TimestampSigner(salt=SOL_PRIKAZ).sign_object(name, compress=True)
        return reverse("mediji:lokalna_datoteka", kwargs={"potpis": potpis})


def procitaj_lokalni_potpis(potpis: str) -> str | None:
    """Ime datoteke iz potpisanog linka, ili None ako potpis ne valja ili je istekao."""
    try:
        return signing.TimestampSigner(salt=SOL_PRIKAZ).unsign_object(
            potpis, max_age=settings.MEDIJI_LINK_SEKUNDI
        )
    except signing.BadSignature:  # uključuje i SignatureExpired
        return None


# --- Potpisani link za slanje (PUT) -------------------------------------------------


def potpisani_put(medij, mime: str) -> str:
    """Link na koji preglednik šalje datoteku. Vrijedi MEDIJI_UPLOAD_LINK_SEKUNDI.

    U R2 su vrsta i veličina dio potpisa: R2 odbija PUT s drugim Content-Type ili
    Content-Length. Lokalni prijem isto provjerava iz potpisanog tokena.
    """
    if koristi_r2():
        return r2_klijent().generate_presigned_url(
            "put_object",
            Params={
                "Bucket": settings.R2_BUCKET,
                "Key": medij.kljuc_izvornika,
                "ContentType": mime,
                "ContentLength": medij.velicina_bajtova,
            },
            ExpiresIn=settings.MEDIJI_UPLOAD_LINK_SEKUNDI,
        )
    token = signing.TimestampSigner(salt=SOL_PRIJEM).sign_object(
        {"m": medij.pk, "k": medij.kljuc_izvornika, "v": medij.velicina_bajtova, "t": mime},
        compress=True,
    )
    return reverse("mediji:lokalni_prijem", kwargs={"medij_id": medij.pk, "token": token})


def procitaj_token_prijema(token: str, medij_id: int) -> dict | None:
    try:
        podaci = signing.TimestampSigner(salt=SOL_PRIJEM).unsign_object(
            token, max_age=settings.MEDIJI_UPLOAD_LINK_SEKUNDI
        )
    except signing.BadSignature:
        return None
    if not isinstance(podaci, dict) or podaci.get("m") != medij_id:
        return None
    return podaci


def velicina_izvornika(kljuc: str) -> int | None:
    """Stvarna veličina poslane datoteke u bajtovima, ili None ako je nema."""
    if koristi_r2():
        from botocore.exceptions import ClientError

        try:
            odgovor = r2_klijent().head_object(Bucket=settings.R2_BUCKET, Key=kljuc)
        except ClientError:
            return None
        return int(odgovor["ContentLength"])
    if not default_storage.exists(kljuc):
        return None
    return default_storage.size(kljuc)


def obrisi(kljuc: str) -> None:
    if kljuc:
        default_storage.delete(kljuc)
