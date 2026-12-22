"""Vlasnički dio: pokojnici i srodnici jednog groba (P-22).

Svaki pokojnik i srodnik dohvaća se preko groba iz dekoratora (grob.pokojnici...),
nikad samo po ID-u iz adrese: tako se ne može dirati tuđi grob.
"""

from django import forms
from django.contrib import messages
from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from aktivacija.forms import PokojnikForm
from jezgra.models import Pokojnik, Srodnik
from jezgra.tekst import jedan_red

from .dozvole import vlasnik_groba

# --- Pomoćne funkcije ---------------------------------------------------------


def _sljedeci_redoslijed(skup) -> int:
    return (skup.aggregate(najveci=Max("redoslijed"))["najveci"] or 0) + 1


def _pomakni(skup, objekt, smjer) -> None:
    """Zamijeni mjesto sa susjedom iznad ("gore") ili ispod ("dolje") i prenumeriraj sve."""
    with transaction.atomic():
        poredak = list(skup.select_for_update().order_by("redoslijed", "id"))
        indeks = next(i for i, o in enumerate(poredak) if o.pk == objekt.pk)
        susjed = indeks - 1 if smjer == "gore" else indeks + 1
        if smjer in ("gore", "dolje") and 0 <= susjed < len(poredak):
            poredak[indeks], poredak[susjed] = poredak[susjed], poredak[indeks]
        for broj, o in enumerate(poredak, start=1):
            o.redoslijed = broj
        type(objekt).objects.bulk_update(poredak, ["redoslijed"])


def _pokojnik(grob, pokojnik_id):
    return get_object_or_404(grob.pokojnici, pk=pokojnik_id)


def _srodnik(grob, srodnik_id):
    return get_object_or_404(
        Srodnik.objects.select_related("pokojnik"), pk=srodnik_id, pokojnik__grob=grob
    )


# --- Forma za srodnika --------------------------------------------------------


class SrodnikForm(forms.Form):
    POKOJNIK, ZIVA = "pokojnik", "ziva"

    vrsta_srodstva = forms.ChoiceField(
        label=gettext_lazy("Srodstvo"), choices=Srodnik.VrstaSrodstva.choices
    )
    vrsta_osobe = forms.ChoiceField(
        label=gettext_lazy("Tko je ta osoba?"),
        choices=[
            (POKOJNIK, gettext_lazy("Pokojnik koji već ima profil")),
            (ZIVA, gettext_lazy("Živuća osoba")),
        ],
        widget=forms.RadioSelect,
    )
    povezani_pokojnik = forms.ModelChoiceField(
        label=gettext_lazy("Pokojnik"), queryset=Pokojnik.objects.none(), required=False
    )
    ime_i_prezime = forms.CharField(
        label=gettext_lazy("Ime i prezime živuće osobe"), max_length=200, required=False
    )
    pristanak_na_prikaz = forms.BooleanField(
        label=gettext_lazy("Osoba je pristala da se njezino ime prikaže na profilu"),
        required=False,
    )

    def __init__(self, *args, pokojnik, **kwargs):
        super().__init__(*args, **kwargs)
        self.pokojnik = pokojnik
        # Povezati se može s pokojnicima iz ovog groba i iz drugih grobova ISTOG kontakta
        # za prijavu. Za ostale grobove vezu radimo mi u adminu.
        polje = self.fields["povezani_pokojnik"]
        polje.queryset = (
            Pokojnik.objects.filter(grob__kontakt_za_prijavu_id=pokojnik.grob.kontakt_za_prijavu_id)
            .exclude(pk=pokojnik.pk)
            .select_related("grob")
            .order_by("grob__naziv", "redoslijed", "id")
        )
        polje.choices = self._izbor_po_grobovima(polje.queryset, pokojnik.grob_id)

    @staticmethod
    def _izbor_po_grobovima(pokojnici, grob_id):
        """Padajući izbornik grupiran po grobovima: prvo ovaj grob, zatim ostali grobovi
        istog kontakta za prijavu. Valjanost odabira i dalje provjerava queryset polja."""
        grupe = {}
        for p in pokojnici:
            grupe.setdefault(p.grob, []).append((p.pk, str(p)))
        izbor = [("", "---------")]
        for grob, clanovi in sorted(grupe.items(), key=lambda g: g[0].pk != grob_id):
            if grob.pk == grob_id:
                naslov = _("U ovom grobu")
            else:
                naslov = _("Grob „%(naziv)s”") % {"naziv": grob.naziv}
            izbor.append((naslov, clanovi))
        return izbor

    def clean(self):
        podaci = super().clean()
        vrsta_osobe = podaci.get("vrsta_osobe")
        if vrsta_osobe == self.POKOJNIK:
            povezani = podaci.get("povezani_pokojnik")
            if povezani is None:
                self.add_error("povezani_pokojnik", _("Odaberite pokojnika."))
            elif self.pokojnik.srodnici.filter(povezani_pokojnik=povezani).exists():
                self.add_error("povezani_pokojnik", _("Ta je osoba već upisana kao srodnik."))
            podaci["ime_i_prezime"] = ""
            podaci["pristanak_na_prikaz"] = False
        elif vrsta_osobe == self.ZIVA:
            podaci["povezani_pokojnik"] = None
            podaci["ime_i_prezime"] = jedan_red(podaci.get("ime_i_prezime", ""))
            if not podaci["ime_i_prezime"]:
                self.add_error("ime_i_prezime", _("Upišite ime i prezime."))
            if not podaci.get("pristanak_na_prikaz"):
                # Bez pristanka ime živuće osobe ne smije na profil (odluka 3a, GDPR).
                self.add_error(
                    "pristanak_na_prikaz",
                    _("Ime živuće osobe možete upisati samo ako je ona na to pristala."),
                )
        return podaci

    def spremi(self) -> Srodnik:
        podaci = self.cleaned_data
        return Srodnik.objects.create(
            pokojnik=self.pokojnik,
            vrsta_srodstva=podaci["vrsta_srodstva"],
            povezani_pokojnik=podaci["povezani_pokojnik"],
            ime_i_prezime=podaci["ime_i_prezime"],
            pristanak_na_prikaz=podaci["pristanak_na_prikaz"],
            redoslijed=_sljedeci_redoslijed(self.pokojnik.srodnici),
        )


# --- Pregled groba i pokojnici ------------------------------------------------


def _kontekst_groba(grob):
    return {"grob": grob, "kod": grob.plocica.kod, "pokojnici": list(grob.pokojnici.all())}


@vlasnik_groba
def grob(request, grob):
    """Pregled jednog groba: pokojnici i linkovi na ostale dijelove."""
    return render(request, "vlasnik/grob.html", _kontekst_groba(grob))


def _stranica_pokojnika(request, grob, pokojnik, forma, forma_srodnika=None, status=200):
    kontekst = {"grob": grob, "kod": grob.plocica.kod, "pokojnik": pokojnik, "forma": forma}
    if pokojnik is not None:
        kontekst |= _kontekst_srodnika(grob, pokojnik, forma_srodnika)
    return render(request, "vlasnik/pokojnik.html", kontekst, status=status)


@vlasnik_groba
def pokojnik_novi(request, grob):
    # Dodavanje pokojnika u postojeći grob je u MVP-u slobodno (OP-2); izvještaj ih broji (P-37).
    forma = PokojnikForm(request.POST or None)
    if request.method == "POST":
        if not forma.is_valid():
            return _stranica_pokojnika(request, grob, None, forma, status=400)
        pokojnik = forma.save(commit=False)
        pokojnik.grob = grob
        pokojnik.redoslijed = _sljedeci_redoslijed(grob.pokojnici)
        pokojnik.save()
        messages.success(request, _("Pokojnik je dodan. Sada možete upisati i obitelj."))
        return redirect("vlasnik:pokojnik", kod=grob.plocica.kod, pokojnik_id=pokojnik.pk)
    return _stranica_pokojnika(request, grob, None, forma)


@vlasnik_groba
def pokojnik(request, grob, pokojnik_id):
    pokojnik = _pokojnik(grob, pokojnik_id)
    forma = PokojnikForm(request.POST or None, instance=pokojnik)
    if request.method == "POST":
        if not forma.is_valid():
            pokojnik.refresh_from_db()  # u naslovu ostaje spremljeno ime
            return _stranica_pokojnika(request, grob, pokojnik, forma, status=400)
        forma.save()
        messages.success(request, _("Podaci su spremljeni."))
        return redirect("vlasnik:pokojnik", kod=grob.plocica.kod, pokojnik_id=pokojnik.pk)
    return _stranica_pokojnika(request, grob, pokojnik, forma)


@vlasnik_groba
def pokojnik_obrisi(request, grob, pokojnik_id):
    """Brisanje uz potvrdu upisom imena. Mediji u spremniku brišu se od P-31."""
    pokojnik = _pokojnik(grob, pokojnik_id)
    greska = None
    if request.method == "POST":
        # Usporedba bez obzira na velika slova i višak razmaka (i u spremljenom imenu).
        upisano = jedan_red(request.POST.get("potvrda_ime", "")).casefold()
        if upisano == jedan_red(str(pokojnik)).casefold():
            ime = str(pokojnik)
            pokojnik.delete()
            messages.success(request, _("Profil „%(ime)s” je obrisan.") % {"ime": ime})
            return redirect("vlasnik:grob", kod=grob.plocica.kod)
        greska = _("Upisano ime nije jednako imenu pokojnika. Ništa nije obrisano.")
    kontekst = {"grob": grob, "kod": grob.plocica.kod, "pokojnik": pokojnik, "greska": greska}
    return render(request, "vlasnik/pokojnik_brisanje.html", kontekst, status=400 if greska else 200)


@vlasnik_groba
@require_POST
def pokojnik_pomakni(request, grob, pokojnik_id):
    _pomakni(grob.pokojnici, _pokojnik(grob, pokojnik_id), request.POST.get("smjer"))
    if request.htmx:
        return render(request, "vlasnik/_pokojnici.html", _kontekst_groba(grob))
    return redirect("vlasnik:grob", kod=grob.plocica.kod)


# --- Srodnici -----------------------------------------------------------------


def _kontekst_srodnika(grob, pokojnik, forma_srodnika=None):
    return {
        "grob": grob,
        "kod": grob.plocica.kod,
        "pokojnik": pokojnik,
        "srodnici": list(pokojnik.srodnici.select_related("povezani_pokojnik")),
        "forma_srodnika": forma_srodnika or SrodnikForm(pokojnik=pokojnik),
    }


def _odgovor_srodnika(request, grob, pokojnik, forma_srodnika=None, status=200):
    """HTMX dobiva samo dio sa srodnicima, a običan zahtjev cijelu stranicu."""
    if request.htmx:
        kontekst = _kontekst_srodnika(grob, pokojnik, forma_srodnika)
        # HTMX ne zamjenjuje sadržaj za odgovore 4xx, pa i greške forme idu sa 200.
        return render(request, "vlasnik/_srodnici.html", kontekst)
    if forma_srodnika is not None:
        forma = PokojnikForm(instance=pokojnik)
        return _stranica_pokojnika(request, grob, pokojnik, forma, forma_srodnika, status=status)
    return redirect("vlasnik:pokojnik", kod=grob.plocica.kod, pokojnik_id=pokojnik.pk)


@vlasnik_groba
@require_POST
def srodnik_novi(request, grob, pokojnik_id):
    pokojnik = _pokojnik(grob, pokojnik_id)
    forma = SrodnikForm(request.POST, pokojnik=pokojnik)
    if not forma.is_valid():
        return _odgovor_srodnika(request, grob, pokojnik, forma, status=400)
    forma.spremi()
    return _odgovor_srodnika(request, grob, pokojnik)


@vlasnik_groba
@require_POST
def srodnik_obrisi(request, grob, srodnik_id):
    srodnik = _srodnik(grob, srodnik_id)
    srodnik.delete()
    return _odgovor_srodnika(request, grob, srodnik.pokojnik)


@vlasnik_groba
@require_POST
def srodnik_pomakni(request, grob, srodnik_id):
    srodnik = _srodnik(grob, srodnik_id)
    _pomakni(srodnik.pokojnik.srodnici, srodnik, request.POST.get("smjer"))
    return _odgovor_srodnika(request, grob, srodnik.pokojnik)
