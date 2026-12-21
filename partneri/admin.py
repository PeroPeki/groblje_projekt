"""Stranica „Mjesečni izvještaj” u adminu (P-37), samo za osoblje (is_staff)."""

from django.contrib import admin
from django.template.response import TemplateResponse
from django.utils.translation import gettext as _

from .forms import IzvjestajForm
from .izvjestaji import csv_odgovor, mjesecni_izvjestaj, prosli_mjesec
from .models import MjesecniIzvjestaj


@admin.register(MjesecniIzvjestaj)
class MjesecniIzvjestajAdmin(admin.ModelAdmin):
    """Umjesto popisa partnera prikazuje izvještaj. Ništa se ne dodaje, ne mijenja i ne briše."""

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_staff

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_staff

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        # Samo stranica izvještaja; admin_view provjerava prijavu i is_staff.
        from django.urls import path

        return [path("", self.admin_site.admin_view(self.izvjestaj), name="partneri_mjesecniizvjestaj_changelist")]

    def izvjestaj(self, request):
        godina, mjesec = prosli_mjesec()
        forma = IzvjestajForm(request.GET or None, initial={"godina": godina, "mjesec": mjesec})
        izvjestaj = None
        if forma.is_bound and forma.is_valid():
            podaci = forma.cleaned_data
            izvjestaj = mjesecni_izvjestaj(podaci["partner"], podaci["godina"], podaci["mjesec"])
            if request.GET.get("csv"):
                return csv_odgovor(izvjestaj)
        upit = request.GET.copy()
        upit["csv"] = "1"
        kontekst = {
            **self.admin_site.each_context(request),
            "title": _("Mjesečni izvještaj"),
            "opts": self.model._meta,
            "forma": forma,
            "izvjestaj": izvjestaj,
            "url_csv": "?" + upit.urlencode(),
        }
        return TemplateResponse(request, "admin/partneri/izvjestaj.html", kontekst)
