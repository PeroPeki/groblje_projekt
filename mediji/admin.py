from django.contrib import admin, messages
from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django_q.tasks import async_task

from . import pohrana
from .models import Medij


@admin.register(Medij)
class MedijAdmin(admin.ModelAdmin):
    list_display = ("__str__", "vrsta", "status", "skriven", "velicina_bajtova", "stvoreno")
    list_filter = ("vrsta", "status", "skriven")
    list_select_related = ("pokojnik",)
    search_fields = ("opis", "pokojnik__ime", "pokojnik__prezime", "pokojnik__grob__naziv")
    raw_id_fields = ("pokojnik",)
    readonly_fields = (
        "kljuc_izvornika",
        "velicina_bajtova",
        "trajanje_sekundi",
        "sirina",
        "visina",
        "poruka_greske",
        "stvoreno",
    )
    actions = ["ponovno_obradi"]

    @admin.action(description=gettext_lazy("Ponovno obradi (samo mediji s greškom)"))
    def ponovno_obradi(self, request, queryset):
        """Medij s greškom vraća u obradu, ako je izvornik još u pohrani (P-35).

        Izvornik se briše kad ponovni pokušaj nema smisla (npr. predug video),
        a takav medij vlasnik mora poslati ponovno.
        """
        pokrenuto, bez_izvornika = 0, 0
        for medij in queryset.filter(status=Medij.Status.GRESKA):
            if not medij.kljuc_izvornika or pohrana.velicina_izvornika(medij.kljuc_izvornika) is None:
                bez_izvornika += 1
                continue
            # update() uz uvjet na status: dvostruki klik ne pokreće obradu dvaput.
            if Medij.objects.filter(pk=medij.pk, status=Medij.Status.GRESKA).update(
                status=Medij.Status.U_OBRADI, poruka_greske=""
            ):
                transaction.on_commit(lambda pk=medij.pk: async_task("mediji.zadaci.obradi", pk))
                pokrenuto += 1
        preskoceno = queryset.exclude(status=Medij.Status.GRESKA).count()
        if pokrenuto:
            self.message_user(request, _("Ponovna obrada pokrenuta za %(broj)s medija.") % {"broj": pokrenuto})
        if bez_izvornika:
            self.message_user(
                request,
                _("Izvornik više ne postoji za %(broj)s medija. Vlasnik ih mora poslati ponovno.")
                % {"broj": bez_izvornika},
                messages.WARNING,
            )
        if preskoceno:
            self.message_user(
                request,
                _("Preskočeno je %(broj)s medija koji nisu u statusu „greška”.") % {"broj": preskoceno},
                messages.WARNING,
            )
