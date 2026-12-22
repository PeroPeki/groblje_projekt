"""P-27: pozadinski zadaci i dnevni raspored."""

from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.test import TestCase
from django.utils import timezone
from django_q.models import Schedule, Success
from django_q.tasks import async_task

from mediji import zadaci
from mediji.models import Medij

from .pomocno import PrivremeniMediji, napravi_grob


class PostavkeRedaTest(TestCase):
    def test_retry_je_veci_od_timeouta(self):
        self.assertGreater(settings.Q_CLUSTER["retry"], settings.Q_CLUSTER["timeout"])
        self.assertEqual(settings.Q_CLUSTER["workers"], 1)
        self.assertEqual(settings.Q_CLUSTER["orm"], "default")

    def test_u_testovima_zadatak_radi_sinkrono(self):
        async_task("mediji.zadaci.proba", 5)
        self.assertEqual(Success.objects.get().result, "proba 5")

    def test_raspored_iz_migracije(self):
        funkcije = set(Schedule.objects.filter(schedule_type=Schedule.DAILY).values_list("func", flat=True))
        # Druge aplikacije dodaju svoje (npr. jezgra: brisanje starih izvoza, P-36).
        self.assertLessEqual({"mediji.zadaci.ocisti_pokusaje", "mediji.zadaci.ocisti_nedovrsene"}, funkcije)

    def test_ciscenje_pokusaja_zove_naredbu(self):
        with mock.patch("mediji.zadaci.call_command") as naredba:
            zadaci.ocisti_pokusaje()
        naredba.assert_called_once_with("ocisti_pokusaje")


class NedovrseniUploadTest(PrivremeniMediji, TestCase):
    def test_brisu_se_samo_stari_koji_cekaju_upload(self):
        _, pokojnik, _ = napravi_grob("MED245", "a@example.com")
        stari = Medij.objects.create(pokojnik=pokojnik, vrsta="slika", kljuc_izvornika="ulaz/1/a")
        novi = Medij.objects.create(pokojnik=pokojnik, vrsta="slika", kljuc_izvornika="ulaz/1/b")
        obradjen = Medij.objects.create(pokojnik=pokojnik, vrsta="slika", status=Medij.Status.GOTOV)
        Medij.objects.filter(pk__in=[stari.pk, obradjen.pk]).update(stvoreno=timezone.now() - timedelta(hours=25))
        self.assertEqual(zadaci.ocisti_nedovrsene(), 1)
        self.assertEqual(set(Medij.objects.values_list("pk", flat=True)), {novi.pk, obradjen.pk})


class AdminZadatakaTest(TestCase):
    def test_uspjesni_i_neuspjeli_vidljivi_u_adminu(self):
        from korisnici.models import Korisnik

        admin = Korisnik.objects.create(username="admin", email="admin@example.com", is_superuser=True, is_staff=True)
        self.client.force_login(admin)
        async_task("mediji.zadaci.proba", 5)
        # Neuspjeh se u sinkronom načinu baca kao iznimka, pa se zapisuje kao što bi ga zapisao qcluster.
        from django_q.models import Task

        Task.objects.create(
            id="neuspjeh1", name="neuspjeh", func="mediji.zadaci.ne_postoji", success=False,
            started=timezone.now(), stopped=timezone.now(), result="ValueError",
        )
        self.assertContains(self.client.get("/admin/django_q/success/"), "mediji.zadaci.proba")
        self.assertContains(self.client.get("/admin/django_q/failure/"), "mediji.zadaci.ne_postoji")
        self.assertContains(self.client.get("/admin/django_q/schedule/"), "mediji.zadaci.ocisti_nedovrsene")
