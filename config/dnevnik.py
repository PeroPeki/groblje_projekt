"""Zapisi (logovi) na poslužitelju bez tajnih dijelova adrese (P-41).

Obiteljski link ima token u putanji (/g/<KOD>/o/<token>/), a tko ima token,
vidi grob bez lozinke. Logovi hostinga dostupni su i ljudima koji grob ne smiju
vidjeti, pa se svaki dio putanje dulji od kodova i ID-ova zamjenjuje zvjezdicama,
a upit (?sesame=... iz linka za prijavu) se ne zapisuje.
"""

import logging
import re

# Kod pločice ima 6 znakova, ID najviše 9 znamenki. Tokeni i potpisi imaju 20 i više.
DUGI_DIO = re.compile(r"[^/\s]{20,}")


def skrati_putanju(putanja) -> str:
    """Putanja bez upita i bez dugih dijelova: /g/K7M4QX/o/***/."""
    putanja = str(putanja or "").split("?", 1)[0]
    return DUGI_DIO.sub("***", putanja)


class BezTokena(logging.Filter):
    """Djangov zapis greške ("Internal Server Error: /g/.../o/<token>/") bez tokena.

    Mijenjaju se samo argumenti poruke koji izgledaju kao putanja (počinju s /).
    """

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(_putanja_ili_isto(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: _putanja_ili_isto(v) for k, v in record.args.items()}
        return True


def _putanja_ili_isto(vrijednost):
    if isinstance(vrijednost, str) and vrijednost.startswith("/"):
        return skrati_putanju(vrijednost)
    return vrijednost
