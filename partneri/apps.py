from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PartneriConfig(AppConfig):
    """Mjesečni izvještaj o aktivacijama (P-37) i pregled za partnera (P-38)."""

    name = "partneri"
    verbose_name = _("Partneri: izvještaji")
