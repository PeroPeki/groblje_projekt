from django import forms
from django.utils.translation import gettext_lazy as _

from jezgra.models import Partner

MJESECI = [(m, f"{m:02d}") for m in range(1, 13)]


class IzvjestajForm(forms.Form):
    """Odabir partnera i mjeseca za izvještaj u adminu (GET forma)."""

    partner = forms.ModelChoiceField(label=_("Partner"), queryset=Partner.objects.order_by("naziv"))
    godina = forms.IntegerField(label=_("Godina"), min_value=2020, max_value=2100)
    mjesec = forms.TypedChoiceField(label=_("Mjesec"), choices=MJESECI, coerce=int)
