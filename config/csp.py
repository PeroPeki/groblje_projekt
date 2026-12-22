"""Content-Security-Policy (sigurnosni pregled, S-10). Ugrađeni CSP iz Djanga 6.1.

Politika dopušta samo naše datoteke. Predlošci nemaju umetnutih skripti, atributa
događaja (onclick=) ni atributa style, pa ni 'unsafe-inline' nije potreban; to
provjerava config/tests_csp.py. HTMX ne koristi eval (htmx-config u base.html).
"""

from urllib.parse import urlsplit

from django.utils.csp import CSP


def _r2_izvori(r2_endpoint: str) -> list[str]:
    """Adresa R2 endpointa i njegove poddomene (spremnik u nazivu hosta ili u putanji)."""
    if not r2_endpoint:
        return []
    adresa = urlsplit(r2_endpoint.strip())
    if not adresa.scheme or not adresa.hostname:
        return []
    return [f"{adresa.scheme}://{adresa.netloc}", f"{adresa.scheme}://*.{adresa.netloc}"]


def politika(r2_endpoint: str = "") -> dict[str, list[str]]:
    # Slike i video prikazuju se potpisanim linkovima na R2, a upload ide PUT-om izravno u R2.
    mediji = [CSP.SELF, *_r2_izvori(r2_endpoint)]
    return {
        "default-src": [CSP.SELF],
        "script-src": [CSP.SELF],
        "style-src": [CSP.SELF],
        "img-src": mediji,
        "media-src": mediji,
        "connect-src": mediji,
        "font-src": [CSP.SELF],
        "object-src": [CSP.NONE],
        "base-uri": [CSP.NONE],
        "form-action": [CSP.SELF],
        "frame-ancestors": [CSP.NONE],  # uz X-Frame-Options: DENY
    }


def politika_stranice_greske(osnovna: dict) -> dict:
    """Stranica 500 ne učitava ništa (ni CSS), pa ima vlastite stilove u predlošku. Skripti nema."""
    return {**osnovna, "style-src": [CSP.SELF, CSP.UNSAFE_INLINE]}
