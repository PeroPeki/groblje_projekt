from django.contrib import admin, messages
from django.db.models import Case, Value, When
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from jezgra.models import Pokojnik
from mediji.models import Medij

from .models import ROK_ODGOVORA_NA_PRIJAVU, PorukaSjecanja, PrijavaSadrzaja


@admin.register(PorukaSjecanja)
class PorukaSjecanjaAdmin(admin.ModelAdmin):
    list_display = ("ime_autora", "pokojnik", "status", "skrivena", "stvoreno")
    list_filter = ("status", "skrivena")
    search_fields = ("ime_autora", "tekst", "pokojnik__ime", "pokojnik__prezime")
    raw_id_fields = ("pokojnik",)
    readonly_fields = ("stvoreno", "odluceno_u")


class PrekoracenRokFilter(admin.SimpleListFilter):
    """Neriješene prijave starije od 7 dana (odluka 19: odgovaramo u roku od 7 dana)."""

    title = _("rok odgovora")
    parameter_name = "rok"

    def lookups(self, request, model_admin):
        return [("prekoracen", _("Prekoračen rok"))]

    def queryset(self, request, queryset):
        if self.value() == "prekoracen":
            return queryset.exclude(status=PrijavaSadrzaja.Status.RIJESENA).filter(
                stvoreno__lt=timezone.now() - ROK_ODGOVORA_NA_PRIJAVU
            )
        return queryset


# Zahtjev živuće osobe za uklanjanje vlastite slike ima prednost (odluka 19, GDPR).
PRVO_OSOBNI_ZAHTJEVI = Case(
    When(razlog=PrijavaSadrzaja.Razlog.NA_SLICI_SAM, then=Value(0)), default=Value(1)
).asc()


@admin.register(PrijavaSadrzaja)
class PrijavaSadrzajaAdmin(admin.ModelAdmin):
    list_display = (
        "osobni_zahtjev",
        "razlog",
        "sadrzaj",
        "pokojnik",
        "status",
        "stvoreno",
        "rok_odgovora",
        "rok_prekoracen",
    )
    list_filter = (PrekoracenRokFilter, "status", "razlog")
    list_select_related = ("pokojnik", "medij__pokojnik", "poruka")  # medij se ispisuje s pokojnikom
    ordering = (PRVO_OSOBNI_ZAHTJEVI, "-stvoreno")
    search_fields = ("opis", "email_prijavitelja", "pokojnik__ime", "pokojnik__prezime")
    raw_id_fields = ("pokojnik", "medij", "poruka")
    readonly_fields = ("stvoreno", "rijeseno_u", "rok_odgovora")
    actions = ["sakrij_sadrzaj", "oznaci_rijeseno"]

    @admin.display(description=_("na slici sam ja"), boolean=True)
    def osobni_zahtjev(self, obj):
        return obj.razlog == PrijavaSadrzaja.Razlog.NA_SLICI_SAM

    @admin.display(description=_("sadržaj"))
    def sadrzaj(self, obj):
        if obj.medij_id:
            return str(obj.medij)
        if obj.poruka_id:
            return _("poruka #%(id)s") % {"id": obj.poruka_id}
        return _("profil")

    @admin.display(description=_("rok odgovora"))
    def rok_odgovora(self, obj):
        return obj.rok_odgovora

    @admin.display(description=_("rok prekoračen"), boolean=True)
    def rok_prekoracen(self, obj):
        if obj.status == PrijavaSadrzaja.Status.RIJESENA or obj.rok_odgovora is None:
            return False
        return obj.rok_odgovora < timezone.now()

    @admin.action(description=_("Sakrij prijavljeni sadržaj"))
    def sakrij_sadrzaj(self, request, queryset):
        """Medij ili poruka postaju skriveni; vlasnik ih ne može vratiti (CLAUDE.md, pravilo 6)."""
        sakriveno, profili = 0, 0
        for prijava in queryset:
            if prijava.medij_id:
                Medij.objects.filter(pk=prijava.medij_id).update(skriven=True)
                # Skrivena slika ne smije ostati ni profilna.
                Pokojnik.objects.filter(profilna_slika_id=prijava.medij_id).update(profilna_slika=None)
            elif prijava.poruka_id:
                PorukaSjecanja.objects.filter(pk=prijava.poruka_id).update(skrivena=True)
            else:
                profili += 1
                continue
            sakriveno += 1
            if prijava.status == PrijavaSadrzaja.Status.NOVA:
                prijava.status = PrijavaSadrzaja.Status.U_OBRADI
                prijava.save(update_fields=["status"])
        if sakriveno:
            self.message_user(
                request,
                ngettext("Sakriven je %(broj)d sadržaj.", "Sakriveno je sadržaja: %(broj)d.", sakriveno)
                % {"broj": sakriveno},
                messages.SUCCESS,
            )
        if profili:
            self.message_user(
                request,
                _("Prijave cijelog profila (%(broj)d) treba riješiti ručno: profil se ne skriva jednim klikom.")
                % {"broj": profili},
                messages.WARNING,
            )

    @admin.action(description=_("Označi riješeno"))
    def oznaci_rijeseno(self, request, queryset):
        broj = queryset.exclude(status=PrijavaSadrzaja.Status.RIJESENA).update(
            status=PrijavaSadrzaja.Status.RIJESENA, rijeseno_u=timezone.now()
        )
        self.message_user(request, _("Riješenih prijava: %(broj)d.") % {"broj": broj}, messages.SUCCESS)
