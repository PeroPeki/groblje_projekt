"""Pravila za lozinku groba (odluka 5). Koriste ih aktivacija i vlasnički dio."""

import functools
import re
import unicodedata

from django.contrib.auth.password_validation import CommonPasswordValidator
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

MIN_DULJINA_LOZINKE_GROBA = 6
MAX_DULJINA_LOZINKE_GROBA = 128


def normaliziraj_lozinku_groba(lozinka: str) -> str:
    """Razmaci na početku i kraju se ne računaju (mobitel ih često sam doda)."""
    return (lozinka or "").strip()


def provjeri_lozinku_groba(lozinka: str) -> None:
    """Baca ValidationError ako lozinka groba nije dopuštene duljine."""
    duljina = len(normaliziraj_lozinku_groba(lozinka))
    if duljina < MIN_DULJINA_LOZINKE_GROBA:
        raise ValidationError(
            _("Lozinka mora imati najmanje %(min)s znakova.") % {"min": MIN_DULJINA_LOZINKE_GROBA},
            code="prekratka_lozinka",
        )
    if duljina > MAX_DULJINA_LOZINKE_GROBA:
        raise ValidationError(
            _("Lozinka smije imati najviše %(max)s znakova.") % {"max": MAX_DULJINA_LOZINKE_GROBA},
            code="preduga_lozinka",
        )


# --- Česte i očite lozinke (sigurnosni pregled, S-8) ------------------------
# Vrijede samo kad se lozinka postavlja kroz formu (aktivacija, postavke vlasnika).
# Postojeće lozinke ostaju valjane: provjera lozinke na zaključanom ekranu ih ne gleda.

# Riječi koje se uz grob prve pogađaju. Brojevi na početku i kraju se ne računaju
# („obitelj2024”), a uspoređuje se bez dijakritike i razmaka.
CESTE_RIJECI = frozenset(
    {
        "lozinka", "sifra", "zaporka", "tajna", "tajno", "password", "pasword", "test",
        "obitelj", "obitelji", "groblje", "grob", "spomen", "vjecnaspomen", "sjecanje",
        "pokoj", "pokojni", "pokojna", "pocivaj", "pocivajumiru", "mir", "amen", "bog",
        "isus", "marija", "andeo", "andjeo", "nebo", "ljubav", "volimte", "volimvas",
        "mama", "tata", "baka", "djed", "nona", "nono", "majka", "otac",
        "zagreb", "split", "rijeka", "osijek", "zadar", "hrvatska", "croatia",
    }
)
# Nizovi znakova na tipkovnici i u abecedi („123456”, „qwertz”, „abcdef”, i unatrag).
_NIZOVI = ("01234567890", "abcdefghijklmnopqrstuvwxyz", "qwertzuiop", "qwertyuiop", "asdfghjkl", "yxcvbnm", "zxcvbnm")
_NIZOVI = _NIZOVI + tuple(niz[::-1] for niz in _NIZOVI)
_ZNAMENKE = "0123456789"

def _pojednostavi(tekst: str) -> str:
    """Mala slova, bez dijakritike i bez znakova koji nisu slova ili brojke."""
    tekst = unicodedata.normalize("NFKD", tekst.lower().replace("đ", "d"))
    return "".join(znak for znak in tekst if znak.isalnum() and not unicodedata.combining(znak))


def _rijeci(tekst: str) -> set[str]:
    return {_pojednostavi(rijec) for rijec in re.split(r"[\W_]+", tekst) if len(_pojednostavi(rijec)) >= 3}


@functools.cache
def _ceste_lozinke() -> frozenset[str]:
    # Djangov popis od 20 000 najčešćih lozinaka (isti kao za lozinke korisnika).
    return frozenset(CommonPasswordValidator().passwords)


def provjeri_snagu_lozinke_groba(lozinka: str, *, naziv: str = "", kod: str = "") -> None:
    """Baca ValidationError za čestu ili očitu lozinku, ili onu iz naziva groba i koda pločice.

    Naziv groba i kod pločice vidi svatko tko skenira pločicu, pa ne smiju biti lozinka.
    """
    cista = normaliziraj_lozinku_groba(lozinka).lower()
    jednostavna = _pojednostavi(cista)
    osnova = jednostavna.strip(_ZNAMENKE)

    if kod and _pojednostavi(kod) in jednostavna:
        raise _greska_naziva()
    if naziv and osnova and (osnova == _pojednostavi(naziv) or osnova in _rijeci(naziv)):
        raise _greska_naziva()

    ocita = (
        len(set(jednostavna)) < 3  # „111111”, „ababab”, samo crtice
        or any(jednostavna in niz for niz in _NIZOVI)
        or cista in _ceste_lozinke()
        or jednostavna in _ceste_lozinke()
        or osnova in CESTE_RIJECI
    )
    if ocita:
        raise ValidationError(
            _(
                "Ova lozinka je prečesta ili prejednostavna, pa se lako pogađa. "
                "Odaberite drugu, npr. dvije ili tri riječi koje obitelj lako pamti."
            ),
            code="cesta_lozinka",
        )


def _greska_naziva() -> ValidationError:
    return ValidationError(
        _("Lozinka ne smije sadržavati naziv groba ni kod pločice: njih vidi svatko tko skenira pločicu."),
        code="lozinka_iz_naziva",
    )
