"""Osnovna automatska provjera pristupačnosti HTML-a (WCAG 2.1 AA), za testove.

Ne zamjenjuje provjeru čitačem zaslona (VoiceOver, TalkBack): hvata samo ono
što se vidi iz samog HTML-a. Koriste je jezgra/tests_pristupacnost.py i drugi testovi.
"""

from html.parser import HTMLParser

# Polja koja korisnik ne ispunjava pa im ne treba oznaka.
BEZ_OZNAKE = {"hidden", "submit", "button", "reset", "image"}
PRAZNE = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# Tekst linka ili gumba koji izvan konteksta ništa ne znači.
NEJASNI_TEKSTOVI = {"ovdje", "klikni", "kliknite", "kliknite ovdje", "više", "link"}


class _Element:
    def __init__(self, oznaka, atributi, roditelj):
        self.oznaka = oznaka
        self.atributi = atributi
        self.roditelj = roditelj
        self.tekst = []

    def preci(self):
        e = self.roditelj
        while e is not None:
            yield e
            e = e.roditelj


class _Citac(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.korijen = _Element("#dokument", {}, None)
        self.trenutni = self.korijen
        self.elementi = []

    def handle_starttag(self, oznaka, atributi):
        element = _Element(oznaka, dict(atributi), self.trenutni)
        self.elementi.append(element)
        if oznaka not in PRAZNE:
            self.trenutni = element

        if oznaka == "img":
            # alt slike je tekst linka ili gumba u kojem je slika.
            self.handle_data(" " + (element.atributi.get("alt") or "") + " ")

    def handle_startendtag(self, oznaka, atributi):
        self.handle_starttag(oznaka, atributi)
        if oznaka not in PRAZNE:
            self.trenutni = self.trenutni.roditelj

    def handle_endtag(self, oznaka):
        e = self.trenutni
        while e is not None and e.oznaka != oznaka:
            e = e.roditelj
        if e is not None and e.roditelj is not None:
            self.trenutni = e.roditelj

    def handle_data(self, podaci):
        e = self.trenutni
        while e is not None:
            e.tekst.append(podaci)
            e = e.roditelj


def _tekst(element):
    return " ".join("".join(element.tekst).split())


def problemi(html: str, cijela_stranica: bool = True) -> list[str]:
    """Popis problema na stranici; prazan popis znači da je sve u redu.

    Za HTMX dijelove (cijela_stranica=False) ne provjeravaju se lang, h1 i
    poveznica za preskakanje, jer ih ima stranica u koju se dio umeće.
    """
    citac = _Citac()
    citac.feed(html)
    elementi = citac.elementi
    nadjeni = []

    def po_oznaci(*oznake):
        return [e for e in elementi if e.oznaka in oznake]

    html_el = po_oznaci("html")
    if cijela_stranica and (not html_el or html_el[0].atributi.get("lang") != "hr"):
        nadjeni.append('nema <html lang="hr">')

    naslovi = [int(e.oznaka[1]) for e in po_oznaci("h1", "h2", "h3", "h4", "h5", "h6")]
    if cijela_stranica and naslovi.count(1) != 1:
        nadjeni.append(f"broj <h1> je {naslovi.count(1)}, a treba biti 1")
    if cijela_stranica and naslovi and naslovi[0] != 1:
        nadjeni.append(f"prvi naslov je h{naslovi[0]}, a ne h1")
    for prethodni, sljedeci in zip(naslovi, naslovi[1:]):
        if sljedeci > prethodni + 1:
            nadjeni.append(f"naslov preskače razinu: h{prethodni} pa h{sljedeci}")

    idovi = [e.atributi["id"] for e in elementi if e.atributi.get("id")]
    for id_ in sorted({i for i in idovi if idovi.count(i) > 1}):
        nadjeni.append(f'id="{id_}" se ponavlja')
    postojeci = set(idovi)

    oznake_za = {e.atributi.get("for") for e in po_oznaci("label") if e.atributi.get("for")}
    for polje in po_oznaci("input", "select", "textarea"):
        if polje.atributi.get("type", "text") in BEZ_OZNAKE and polje.oznaka == "input":
            continue
        ima_oznaku = (
            (polje.atributi.get("id") and polje.atributi["id"] in oznake_za)
            or any(p.oznaka == "label" for p in polje.preci())
            or polje.atributi.get("aria-label")
            or polje.atributi.get("aria-labelledby")
        )
        if not ima_oznaku:
            nadjeni.append(f'polje name="{polje.atributi.get("name")}" nema oznaku (label)')
    for oznaka in po_oznaci("label"):
        za = oznaka.atributi.get("for")
        if za is not None and za not in postojeci:
            nadjeni.append(f'<label for="{za}"> ne pokazuje ni na jedno polje')

    for element in elementi:
        for atribut in ("aria-describedby", "aria-labelledby"):
            for id_ in (element.atributi.get(atribut) or "").split():
                if id_ not in postojeci:
                    nadjeni.append(f'{atribut}="{id_}" ne postoji na stranici')
        opisan = element.atributi.get("aria-describedby") or any(
            p.oznaka == "fieldset" and p.atributi.get("aria-describedby") for p in element.preci()
        )  # radio gumbi: grešku opisuje fieldset cijele skupine
        if element.atributi.get("aria-invalid") == "true" and not opisan:
            nadjeni.append(f'polje name="{element.atributi.get("name")}" ima grešku koja nije povezana s njim')
        tabindex = element.atributi.get("tabindex")
        if tabindex and tabindex.lstrip("-").isdigit() and int(tabindex) > 0:
            nadjeni.append(f"tabindex={tabindex} mijenja redoslijed fokusa")
        if "style" in element.atributi:
            nadjeni.append(f"<{element.oznaka}> ima atribut style (stroga CSP)")

    for slika in po_oznaci("img"):
        if "alt" not in slika.atributi:
            nadjeni.append(f'slika {slika.atributi.get("src", "")[:40]} nema alt')

    for element in po_oznaci("a", "button"):
        if element.oznaka == "a" and "href" not in element.atributi:
            continue
        tekst = element.atributi.get("aria-label") or _tekst(element)
        if not tekst:
            nadjeni.append(f"<{element.oznaka}> nema tekst")
        elif tekst.lower().strip(" .:") in NEJASNI_TEKSTOVI:
            nadjeni.append(f"<{element.oznaka}> ima nejasan tekst „{tekst}”")

    for video in po_oznaci("video"):
        if "controls" not in video.atributi:
            nadjeni.append("video nema kontrole")

    for th in po_oznaci("th"):
        if th.atributi.get("scope") not in ("col", "row", "colgroup", "rowgroup"):
            nadjeni.append(f"<th> „{_tekst(th)}” nema scope")

    for skripta in po_oznaci("script"):
        if "src" not in skripta.atributi:
            nadjeni.append("umetnuta <script> (stroga CSP)")

    if cijela_stranica:
        preskoci = [a for a in po_oznaci("a") if a.atributi.get("href") == "#sadrzaj"]
        if not preskoci or "sadrzaj" not in postojeci:
            nadjeni.append("nema poveznice „Preskoči na sadržaj” s ciljem id=sadrzaj")
    return nadjeni
