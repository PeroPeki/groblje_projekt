from django.apps import AppConfig
from django.conf import settings
from django.core import checks


class MedijiConfig(AppConfig):
    name = 'mediji'

    def ready(self):
        from . import signali  # noqa: F401

        checks.register(provjeri_pohranu, checks.Tags.compatibility)


def provjeri_pohranu(app_configs, **kwargs):
    if not settings.DEBUG and not settings.R2_BUCKET:
        return [
            checks.Warning(
                "R2_BUCKET nije postavljen, a DEBUG=False: upload i prikaz medija neće raditi.",
                hint="Upiši R2_* varijable u .env (docs/arhitektura.md).",
                id="mediji.W001",
            )
        ]
    return []
