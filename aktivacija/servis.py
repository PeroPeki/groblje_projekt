"""Aktivacija: trenutak kad neaktivirana pločica postaje QR oznaka groba (odluka 8)."""

import logging

from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext

from jezgra.models import Grob, Plocica
from korisnici.models import Korisnik

log = logging.getLogger(__name__)


class VecAktivirana(Exception):
    """Pločicu je u međuvremenu netko drugi aktivirao."""


# Kontakt za grob čija upisana adresa ne smije biti kontakt za prijavu (administrator,
# osoblje, isključen račun). Račun je isključen i nema lozinku, pa se njime nitko ne
# može prijaviti; pravi kontakt postavljamo u adminu uz potvrdu (odluka 19).
KONTAKT_NA_CEKANJU = "kontakt-na-cekanju@vjecnaspomen.invalid"


def _kontakt_na_cekanju():
    korisnik, _ = Korisnik.objects.get_or_create(
        username=KONTAKT_NA_CEKANJU,
        defaults={"email": KONTAKT_NA_CEKANJU, "is_active": False, "password": make_password(None)},
    )
    return korisnik


def _kontakt_za_prijavu(email):
    """Vraća (korisnik, je_li_novi, je_li_dopustena_adresa) za upisanu e-mail adresu.

    Ishod koji vidi osoba u čarobnjaku isti je za svaku adresu (S-6): adresa
    administratora, osoblja ili isključenog računa ne daje grešku, nego grob dobiva
    kontakt na čekanju, a mi to vidimo u napomeni groba i u zapisu.
    """
    if email.lower() == KONTAKT_NA_CEKANJU:
        return _kontakt_na_cekanju(), False, False
    korisnik = Korisnik.objects.filter(email__iexact=email).order_by("pk").first()
    if korisnik is None:
        try:
            with transaction.atomic():  # savepoint: neuspjeli INSERT ne ruši cijelu aktivaciju
                korisnik = Korisnik(email=email, username=email)
                korisnik.set_unusable_password()  # prijava je samo linkom na e-mail
                korisnik.save()
            return korisnik, True, True
        except IntegrityError:
            # Netko je isti račun stvorio u istom trenutku, ili je korisničko ime zauzeto.
            korisnik = Korisnik.objects.filter(email__iexact=email).order_by("pk").first()
            if korisnik is None:
                return _kontakt_na_cekanju(), False, False

    # Administratori i isključeni računi ne mogu se prijaviti linkom, pa grob ne bi imao tko uređivati.
    if not korisnik.is_active or korisnik.is_staff or korisnik.is_superuser:
        return _kontakt_na_cekanju(), False, False
    # Postojećem računu grob se samo dodaje. Njegove prijave ostaju: nakon aktivacije
    # nitko se više ne prijavljuje automatski, pa svaku prijavu u račun ima samo onaj
    # tko je otvorio link iz e-maila (prije se ovdje mijenjala lozinka da se odjave).
    return korisnik, False, True


def aktiviraj_plocicu(plocica_id, *, naziv, oznaka_grobnog_mjesta, vlasnik_ime, email, lozinka):
    """Stvara grob i označava pločicu aktiviranom, sve ili ništa.

    select_for_update zaključava redak pločice do kraja transakcije, pa dva
    istovremena zahtjeva ne mogu stvoriti dva groba za istu pločicu.
    Vraća (grob, je_li_korisnik_novi).
    """
    grob = Grob(naziv=naziv, oznaka_grobnog_mjesta=oznaka_grobnog_mjesta, vlasnik_ime=vlasnik_ime)
    grob.postavi_lozinku(lozinka)  # hash je spor, pa se računa prije zaključavanja retka

    try:
        with transaction.atomic():
            plocica = Plocica.objects.select_for_update().get(pk=plocica_id)
            if plocica.status != Plocica.Status.NEAKTIVIRANA:
                raise VecAktivirana

            korisnik, novi_korisnik, dopustena = _kontakt_za_prijavu(email)
            if not dopustena:
                grob.napomena = gettext(
                    "%(vrijeme)s, aktivacija: upisana adresa %(email)s pripada administratoru, osoblju "
                    "ili isključenom računu. Kontakt za prijavu treba postaviti uz potvrdu (odluka 19)."
                ) % {"vrijeme": timezone.localtime().strftime("%d. %m. %Y. %H:%M"), "email": email}
            grob.plocica = plocica
            grob.partner = plocica.serija.partner  # odluka 15: partner se kopira iz serije
            grob.kontakt_za_prijavu = korisnik
            grob.save()

            plocica.status = Plocica.Status.AKTIVIRANA
            plocica.aktivirana_u = timezone.now()
            plocica.save(update_fields=["status", "aktivirana_u"])
    except IntegrityError:
        # Baza bez zaključavanja redaka (SQLite): drugi zahtjev je bio brži, a
        # jedinstvena veza grob–pločica je spriječila drugi grob.
        raise VecAktivirana from None
    if not dopustena:
        # Bez adrese u zapisu: dovoljno je da znamo koji grob treba pogledati u adminu.
        log.warning("Aktivacija groba %s: adresa nije dopuštena kao kontakt, grob čeka kontakt.", grob.pk)
    return grob, novi_korisnik
