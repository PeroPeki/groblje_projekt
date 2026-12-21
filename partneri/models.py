"""Partneri nemaju vlastitih tablica: podaci su u jezgra (Partner, SerijaPlocica, Plocica)."""

from django.utils.translation import gettext_lazy as _

from jezgra.models import Partner


class MjesecniIzvjestaj(Partner):
    """Proxy model bez tablice: samo daje stavku „Mjesečni izvještaj” u adminu (P-37)."""

    class Meta:
        proxy = True
        verbose_name = _("mjesečni izvještaj")
        verbose_name_plural = _("mjesečni izvještaj")
