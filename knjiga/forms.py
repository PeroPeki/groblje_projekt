"""Forme knjige sjećanja (P-33) i prijave sadržaja (P-34)."""

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import PrijavaSadrzaja


class MamacForm(forms.Form):
    """Forma s poljem „mamac” (honeypot).

    Ljudi polje ne vide (skriveno je u predlošku), a jednostavni roboti
    ispunjavaju svako polje. Ispunjen mamac znači da poruku ne spremamo, ali
    odgovor ostaje isti kao za uspjeh, da robot ne nauči zaobići zamku.
    """

    web_stranica = forms.CharField(required=False, max_length=200)

    def je_robot(self) -> bool:
        return bool(self.cleaned_data.get("web_stranica"))


class PorukaForm(MamacForm):
    ime_autora = forms.CharField(label=_("Vaše ime"), max_length=100)
    tekst = forms.CharField(label=_("Poruka"), max_length=2000, widget=forms.Textarea(attrs={"rows": 5}))

    field_order = ["ime_autora", "tekst", "web_stranica"]

    def clean_ime_autora(self):
        return self.cleaned_data["ime_autora"].strip()

    def clean_tekst(self):
        return self.cleaned_data["tekst"].strip()


class PrijavaForm(MamacForm):
    razlog = forms.ChoiceField(
        label=_("Razlog prijave"), choices=PrijavaSadrzaja.Razlog.choices, widget=forms.RadioSelect
    )
    opis = forms.CharField(
        label=_("Opišite problem"),
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    email_prijavitelja = forms.EmailField(
        label=_("Vaš e-mail za odgovor"),
        required=False,
        help_text=_("Nije obavezno, ali bez njega Vam ne možemo javiti što smo napravili."),
    )

    field_order = ["razlog", "opis", "email_prijavitelja", "web_stranica"]
