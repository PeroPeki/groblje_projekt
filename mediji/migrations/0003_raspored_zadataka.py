"""Dnevni raspored pozadinskih zadataka (P-27). Migracija je ponovljiva:
ponovno pokretanje samo osvježi postojeće zapise po nazivu."""

from django.db import migrations

RASPORED = [
    ("Čišćenje starih neuspjelih pokušaja", "mediji.zadaci.ocisti_pokusaje"),
    ("Brisanje nedovršenih uploada", "mediji.zadaci.ocisti_nedovrsene"),
]


def stvori(apps, schema_editor):
    Schedule = apps.get_model("django_q", "Schedule")
    for naziv, funkcija in RASPORED:
        Schedule.objects.update_or_create(
            name=naziv,
            defaults={"func": funkcija, "schedule_type": "D", "repeats": -1},
        )


def obrisi(apps, schema_editor):
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.filter(name__in=[naziv for naziv, _ in RASPORED]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("mediji", "0002_putanje_medija"),
        ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more"),
    ]

    operations = [migrations.RunPython(stvori, obrisi)]
