from django import forms
from django.utils.translation import gettext_lazy as _

from jezgra.lozinke import MAX_DULJINA_LOZINKE_GROBA
from jezgra.tekst import jedan_red

from .models import ZahtjevZaPristup

# Skriveno polje („mamac”, honeypot): čovjek ga ne vidi, a jednostavni botovi ga ispune.
POLJE_MAMAC = "web_adresa"


class LozinkaForm(forms.Form):
    lozinka = forms.CharField(
        label=_("Lozinka"),
        max_length=MAX_DULJINA_LOZINKE_GROBA,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


class ZahtjevForm(forms.ModelForm):
    class Meta:
        model = ZahtjevZaPristup
        fields = ["ime", "email", "poruka"]
        labels = {
            "ime": _("Vaše ime i prezime"),
            "email": _("Vaš e-mail"),
            "poruka": _("Poruka obitelji"),
        }
        help_texts = {
            "email": _("Na ovu adresu obitelj Vam može poslati link za pristup."),
            "poruka": _("Npr. tko ste i odakle poznajete pokojnika. Najviše 1000 znakova."),
        }
        widgets = {
            "ime": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "poruka": forms.Textarea(attrs={"rows": 4, "maxlength": 1000}),
        }

    def clean_ime(self):
        ime = jedan_red(self.cleaned_data["ime"])
        if not ime:
            raise forms.ValidationError(_("Upišite ime i prezime."))
        return ime

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()
