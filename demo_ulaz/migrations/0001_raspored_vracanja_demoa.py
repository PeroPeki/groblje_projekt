"""Dnevni raspored vraćanja javnog demoa, po uzoru na jezgra 0005.

Zadatak ne radi ništa dok je DEMO_ULAZ=False. Prvo pokretanje je sljedeće jutro
u 4 sata (Europe/Zagreb), a ne odmah nakon objave. Migracija je ponovljiva.
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import migrations
from django.utils import timezone

NAZIV = "Vraćanje javnog demoa"


def sljedece_jutro():
    zona = ZoneInfo("Europe/Zagreb")
    sutra = timezone.now().astimezone(zona).date() + timedelta(days=1)
    return datetime.combine(sutra, time(4, 0), tzinfo=zona)


def stvori(apps, schema_editor):
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.update_or_create(
        name=NAZIV,
        defaults={
            "func": "demo_ulaz.zadaci.vrati_demo",
            "schedule_type": "D",
            "repeats": -1,
            "next_run": sljedece_jutro(),
        },
    )


def obrisi(apps, schema_editor):
    apps.get_model("django_q", "Schedule").objects.filter(name=NAZIV).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more"),
    ]

    operations = [migrations.RunPython(stvori, obrisi)]
