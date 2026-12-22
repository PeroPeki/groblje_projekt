"""Dnevni raspored brisanja starih izvoza (P-36), po uzoru na mediji 0003.
Migracija je ponovljiva: ponovno pokretanje samo osvježi zapis po nazivu."""

from django.db import migrations

NAZIV = "Brisanje izvoza starijih od 7 dana"


def stvori(apps, schema_editor):
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.update_or_create(
        name=NAZIV,
        defaults={"func": "jezgra.zadaci.obrisi_stare_izvoze", "schedule_type": "D", "repeats": -1},
    )


def obrisi(apps, schema_editor):
    apps.get_model("django_q", "Schedule").objects.filter(name=NAZIV).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("jezgra", "0004_izvoz_groba"),
        ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more"),
    ]

    operations = [migrations.RunPython(stvori, obrisi)]
