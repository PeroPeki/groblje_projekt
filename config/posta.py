"""Slanje e-maila na hostingu (P-42): rezervirane domene se ne šalju.

Demo računi i testni podaci koriste adrese poput ana@example.com. Na javnom demou
takve poruke ne smiju otići SMTP servisu: ne bi stigle nikome, a servis bi ih brojao
kao neisporučene i mogao zbog toga blokirati račun. Zato se primatelji na domenama
rezerviranima za primjere i testove (RFC 2606, RFC 6761) izbacuju i samo bilježe.

Koristi se kroz MAILERS (config/settings.py), pa vrijedi za svako slanje, i iz
pogleda i iz pozadinskih zadataka (qcluster). Lokalni ispis u terminal ostaje bez
filtra, da se demo linkovi za prijavu i dalje vide.
"""

import copy
import logging
from email.utils import parseaddr

from django.core.mail.backends.smtp import EmailBackend as SmtpEmailBackend

log = logging.getLogger(__name__)

# Vršne domene rezervirane za testove i primjere (RFC 2606, RFC 6761).
REZERVIRANE_VRSNE = {"test", "example", "invalid", "localhost"}
# Domene drugog reda rezervirane za primjere (RFC 2606, odjeljak 3), sa svim poddomenama.
REZERVIRANE_DOMENE = {"example.com", "example.net", "example.org"}


def domena_adrese(adresa: str) -> str:
    """Domena iz adrese (i iz oblika „Ime <adresa>”), malim slovima, bez točke na kraju."""
    _, cista = parseaddr(adresa or "")
    if "@" not in cista:
        return ""
    return cista.rsplit("@", 1)[1].strip().rstrip(".").lower()


def je_rezervirana(adresa: str) -> bool:
    """True za adrese koje nikad ne treba stvarno slati (i za adrese bez domene)."""
    domena = domena_adrese(adresa)
    if not domena:
        return True  # bez domene poruka ionako ne može stići
    if domena.rsplit(".", 1)[-1] in REZERVIRANE_VRSNE:
        return True
    return any(domena == d or domena.endswith("." + d) for d in REZERVIRANE_DOMENE)


class FiltarRezerviranihDomena:
    """Dodatak backendu: prije slanja izbacuje primatelje na rezerviranim domenama.

    Poruka bez ijednog stvarnog primatelja se ne šalje. U zapis idu samo domene i
    broj primatelja, nikad tekst poruke (u njemu može biti link za prijavu).
    """

    def send_messages(self, email_messages):
        za_slanje = []
        for poruka in email_messages or []:
            try:
                filtrirana = self._filtriraj(poruka)
            except Exception:
                # Filtar ne smije srušiti zahtjev ni zadatak; poruka tada ne ide nikome.
                log.exception("Filtar e-maila nije uspio; poruka nije poslana.")
                continue
            if filtrirana is not None:
                za_slanje.append(filtrirana)
        if not za_slanje:
            return 0
        return super().send_messages(za_slanje)

    def _filtriraj(self, poruka):
        izbaceni = []
        polja = {}
        for polje in ("to", "cc", "bcc"):
            adrese = list(getattr(poruka, polje, None) or [])
            ostaju = [a for a in adrese if not je_rezervirana(a)]
            izbaceni += [a for a in adrese if je_rezervirana(a)]
            polja[polje] = ostaju
        if not izbaceni:
            return poruka
        domene = sorted({domena_adrese(a) or "?" for a in izbaceni})
        if not any(polja.values()):
            log.info(
                "E-mail nije poslan: svi primatelji (%d) su na rezerviranim domenama (%s).",
                len(izbaceni), ", ".join(domene),
            )
            return None
        log.info(
            "Izostavljeno %d primatelja na rezerviranim domenama (%s).",
            len(izbaceni), ", ".join(domene),
        )
        # Kopija, da se ne mijenja poruka koju je stvorio pozivatelj.
        kopija = copy.copy(poruka)
        for polje, adrese in polja.items():
            setattr(kopija, polje, adrese)
        return kopija


class SmtpBezRezerviranihDomena(FiltarRezerviranihDomena, SmtpEmailBackend):
    """Djangov SMTP backend s filtrom rezerviranih domena (MAILERS na hostingu)."""
