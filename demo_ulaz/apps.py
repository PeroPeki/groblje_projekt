from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DemoUlazConfig(AppConfig):
    """Ulaz u javni demo bez e-maila (/demo/) i zaštita demoa od zlouporabe."""

    name = "demo_ulaz"
    verbose_name = _("Javni demo")
