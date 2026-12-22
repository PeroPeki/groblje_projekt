import math

from django import forms
from django.contrib import admin, messages
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from django.template.defaultfilters import filesizeformat
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.translation import gettext, ngettext
from django_q.tasks import async_task
from django.utils.translation import gettext_lazy as _

from korisnici.models import Korisnik
from mediji.models import Medij
from pristup.models import ObiteljskiLink

from .forms import NovaSerijaForm
from .kodovi import novi_aktivacijski_kod, novi_kod_plocice
from .izvoz import potpisani_link
from .models import Grob, IzvozGroba, Partner, Plocica, Pokojnik, SerijaPlocica, Srodnik
from .qr import zip_s_qr_kodovima

admin.site.site_header = _("Vječna spomen – administracija")
admin.site.site_title = _("Vječna spomen")
admin.site.index_title = _("Administracija")


def zip_odgovor(sadrzaj: bytes, naziv: str) -> HttpResponse:
    odgovor = HttpResponse(sadrzaj, content_type="application/zip")
    odgovor["Content-Disposition"] = f'attachment; filename="{naziv}"'
    return odgovor


# --- Partner, serija, pločica ----------------------------------------------


@admin.register(Partner)
class PartnerAdmin(admin.ModelAdmin):
    list_display = ("naziv", "kontakt_ime", "kontakt_email", "postotak_provizije", "aktivan")
    list_filter = ("aktivan",)
    search_fields = ("naziv", "kontakt_ime", "kontakt_email")


class PlocicaInline(admin.TabularInline):
    model = Plocica
    fields = ("kod", "status", "aktivirana_u")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SerijaPlocica)
class SerijaPlocicaAdmin(admin.ModelAdmin):
    list_display = ("oznaka", "partner", "broj_komada", "maloprodajna_cijena", "stvoreno")
    list_filter = ("partner",)
    search_fields = ("oznaka", "partner__naziv")
    inlines = [PlocicaInline]
    actions = ["preuzmi_qr_serije"]

    def get_readonly_fields(self, request, obj=None):
        # Nakon stvaranja broj komada i partner se ne mijenjaju: pločice već postoje.
        return ("partner", "broj_komada") if obj else ()

    def add_view(self, request, form_url="", extra_context=None):
        """Umjesto obične forme: stvori seriju s pločicama i odmah vrati ZIP."""
        if request.method == "POST":
            form = NovaSerijaForm(request.POST)
            if form.is_valid():
                serija, aktivacijski = self._stvori_seriju(form)
                self.log_addition(request, serija, [{"added": {}}])
                return zip_odgovor(
                    zip_s_qr_kodovima(serija.plocice.order_by("kod"), aktivacijski),
                    f"serija-{serija.oznaka}.zip",
                )
        else:
            form = NovaSerijaForm()

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": _("Nova serija pločica"),
            "form": form,
        }
        return render(request, "admin/jezgra/serijaplocica/nova_serija.html", context)

    @staticmethod
    @transaction.atomic
    def _stvori_seriju(form):
        serija = form.save()
        aktivacijski = {}
        for _i in range(serija.broj_komada):
            plocica = Plocica(serija=serija, kod=novi_kod_plocice())
            kod_za_papir = novi_aktivacijski_kod()
            plocica.postavi_aktivacijski_kod(kod_za_papir)
            plocica.save()
            aktivacijski[plocica.kod] = kod_za_papir
        return serija, aktivacijski

    @admin.action(description=_("Preuzmi QR slike (bez aktivacijskih kodova)"))
    def preuzmi_qr_serije(self, request, queryset):
        plocice = Plocica.objects.filter(serija__in=queryset).order_by("kod")
        return zip_odgovor(zip_s_qr_kodovima(plocice), "qr-kodovi.zip")


@admin.register(Plocica)
class PlocicaAdmin(admin.ModelAdmin):
    list_display = ("kod", "serija", "status", "aktivirana_u", "stvoreno")
    list_filter = ("status", "serija__partner", "serija")
    list_select_related = ("serija__partner",)
    search_fields = ("kod", "serija__oznaka")
    readonly_fields = ("serija", "kod", "aktivacijski_kod_hash", "aktivirana_u", "stvoreno")
    actions = ["preuzmi_qr"]

    def has_add_permission(self, request):
        # Pločice nastaju samo kroz „Nova serija”, da svaka ima aktivacijski kod.
        return False

    @admin.action(description=_("Preuzmi QR slike (bez aktivacijskih kodova)"))
    def preuzmi_qr(self, request, queryset):
        return zip_odgovor(zip_s_qr_kodovima(queryset.order_by("kod")), "qr-kodovi.zip")


# --- Grob, pokojnik, srodnik -------------------------------------------------


class PokojnikInline(admin.TabularInline):
    model = Pokojnik
    fields = ("ime", "prezime", "datum_rodjenja", "datum_smrti", "redoslijed")
    extra = 0
    show_change_link = True


class ObiteljskiLinkInline(admin.TabularInline):
    model = ObiteljskiLink
    fields = ("aktivan", "stvoreno", "ponisteno_u")
    readonly_fields = ("stvoreno", "ponisteno_u")
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


def _podupit(skup, zbroj):
    """Jedna vrijednost po grobu iz skupa grupiranog po grobu, ili 0."""
    return Coalesce(Subquery(skup.order_by().annotate(vrijednost=zbroj).values("vrijednost")[:1]), 0)


class GrobAdminForm(forms.ModelForm):
    """Promjena kontakta za prijavu traži razlog i potvrdu (odluka 19, P-35)."""

    razlog_promjene_kontakta = forms.CharField(
        label=_("Razlog promjene i tko je potvrdio"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        help_text=_(
            "Obavezno kad se mijenja kontakt za prijavu, npr. „potvrda uprave, e-mail od 3. 2.”. "
            "Sprema se u napomenu groba."
        ),
    )

    class Meta:
        model = Grob
        exclude = ("lozinka_hash",)  # hash lozinke se namjerno ne prikazuje nigdje u adminu

    def clean_kontakt_za_prijavu(self):
        kontakt = self.cleaned_data["kontakt_za_prijavu"]
        # Isto pravilo kao u aktivaciji: administrator ili isključen račun ne vodi grob.
        if "kontakt_za_prijavu" in self.changed_data and (
            kontakt.is_staff or kontakt.is_superuser or not kontakt.is_active
        ):
            raise forms.ValidationError(_("Administrator ili isključen račun ne može biti kontakt za prijavu."))
        return kontakt

    def clean(self):
        podaci = super().clean()
        if "kontakt_za_prijavu" in self.changed_data and not podaci.get("razlog_promjene_kontakta", "").strip():
            self.add_error(
                "razlog_promjene_kontakta",
                _("Upišite razlog promjene kontakta i tko ju je potvrdio."),
            )
        return podaci


@admin.register(Grob)
class GrobAdmin(admin.ModelAdmin):
    form = GrobAdminForm
    list_display = (
        "naziv",
        "plocica",
        "partner",
        "kontakt_za_prijavu",
        "broj_pokojnika",
        "broj_slika",
        "minute_videa",
        "datum_aktivacije",
        "javni_prikaz",
    )
    list_filter = ("partner", "javni_prikaz")
    list_select_related = ("plocica", "partner", "kontakt_za_prijavu")
    search_fields = (
        "plocica__kod",
        "naziv",
        "vlasnik_ime",
        "kontakt_za_prijavu__email",
        "oznaka_grobnog_mjesta",
        "pokojnici__ime",
        "pokojnici__prezime",
    )
    readonly_fields = ("otvori_vlasnicki_dio", "verzija_pristupa", "stvoreno", "promijenjeno")
    autocomplete_fields = ("plocica", "kontakt_za_prijavu")
    inlines = [PokojnikInline, ObiteljskiLinkInline]
    actions = ["izvezi_zip"]

    def get_queryset(self, request):
        # Brojevi su podupiti u istom upitu kao popis, pa broj upita ne raste s brojem
        # grobova. Podupiti, a ne JOIN: pretraga po imenu pokojnika dodaje svoj JOIN
        # i udvostručila bi zbrojeve. Mediji s greškom ne troše kvotu (mediji.kvote).
        pokojnici = Pokojnik.objects.filter(grob=OuterRef("pk")).values("grob")
        mediji = (
            Medij.objects.filter(pokojnik__grob=OuterRef("pk"))
            .exclude(status=Medij.Status.GRESKA)
            .values("pokojnik__grob")
        )
        return (
            super()
            .get_queryset(request)
            .annotate(
                broj_pokojnika=_podupit(pokojnici, Count("pk")),
                broj_slika=_podupit(mediji.filter(vrsta=Medij.Vrsta.SLIKA), Count("pk")),
                sekundi_videa=_podupit(mediji.filter(vrsta=Medij.Vrsta.VIDEO), Sum("trajanje_sekundi")),
            )
        )

    def get_actions(self, request):
        akcije = super().get_actions(request)
        # Izvoz sadrži sav sadržaj groba, pa ga pokreće samo superuser.
        if not request.user.is_superuser:
            akcije.pop("izvezi_zip", None)
        return akcije

    @admin.action(description=_("Izvezi u ZIP (podaci, mediji i stranica bez interneta)"))
    def izvezi_zip(self, request, queryset):
        """Izvoz ide u pozadinski zadatak (P-36): veliki grob ima i 2 GB medija."""
        broj = 0
        for grob in queryset:
            izvoz = IzvozGroba.objects.create(grob=grob, zatrazio=request.user)
            transaction.on_commit(lambda pk=izvoz.pk: async_task("jezgra.zadaci.izvezi", pk))
            broj += 1
        poruka = ngettext(
            "Izvoz je pokrenut za %(broj)s grob. Link za preuzimanje pojavit će se pod „%(popis)s” kad ZIP bude gotov.",
            "Izvoz je pokrenut za %(broj)s groba. Linkovi za preuzimanje pojavit će se pod „%(popis)s” kad ZIP-ovi budu gotovi.",
            broj,
        ) % {"broj": broj, "popis": IzvozGroba._meta.verbose_name_plural}
        self.message_user(request, poruka)

    def get_list_display(self, request):
        # Vlasnički dio tuđeg groba otvara samo superuser (vlasnik.dozvole).
        if request.user.is_superuser:
            return (*self.list_display, "otvori_vlasnicki_dio")
        return self.list_display

    @admin.display(description=_("pokojnika"), ordering="broj_pokojnika")
    def broj_pokojnika(self, obj):
        return obj.broj_pokojnika

    @admin.display(description=_("slika"), ordering="broj_slika")
    def broj_slika(self, obj):
        return obj.broj_slika

    @admin.display(description=_("minuta videa"), ordering="sekundi_videa")
    def minute_videa(self, obj):
        # Naviše, kao u traci iskorištenosti: 20 sekundi nije „0 minuta”.
        return math.ceil((obj.sekundi_videa or 0) / 60)

    @admin.display(description=_("aktivirano"), ordering="plocica__aktivirana_u")
    def datum_aktivacije(self, obj):
        return obj.plocica.aktivirana_u

    @admin.display(description=_("vlasnički dio"))
    def otvori_vlasnicki_dio(self, obj):
        if obj is None or obj.pk is None:
            return "–"
        return format_html(
            '<a href="{}">{}</a>',
            reverse("vlasnik:grob", kwargs={"kod": obj.plocica.kod}),
            gettext("Otvori vlasnički dio"),
        )

    def save_model(self, request, obj, form, change):
        if change and "kontakt_za_prijavu" in form.changed_data:
            stari = Korisnik.objects.filter(pk=form.initial.get("kontakt_za_prijavu")).first()
            zapis = gettext("%(vrijeme)s, %(admin)s: kontakt za prijavu %(stari)s → %(novi)s. %(razlog)s") % {
                "vrijeme": timezone.localtime().strftime("%d. %m. %Y. %H:%M"),
                "admin": request.user.get_username(),
                "stari": stari or "–",
                "novi": obj.kontakt_za_prijavu,
                "razlog": form.cleaned_data["razlog_promjene_kontakta"].strip(),
            }
            obj.napomena = f"{obj.napomena.rstrip()}\n{zapis}".strip()
        super().save_model(request, obj, form, change)

    def has_add_permission(self, request):
        # Grob nastaje aktivacijom (P-18 do P-20), koja postavlja i lozinku.
        return False

    def has_delete_permission(self, request, obj=None):
        # OP-7: grob briše samo superuser, jer je pločica fizički na grobu i plaćena.
        return request.user.is_superuser


class SrodnikInline(admin.TabularInline):
    model = Srodnik
    fk_name = "pokojnik"  # Srodnik ima dvije veze na Pokojnika
    fields = ("vrsta_srodstva", "povezani_pokojnik", "ime_i_prezime", "pristanak_na_prikaz", "redoslijed")
    extra = 0


class MedijInline(admin.TabularInline):
    model = Medij
    fields = ("vrsta", "status", "opis", "skriven", "stvoreno")
    readonly_fields = ("vrsta", "status", "opis", "stvoreno")
    extra = 0
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Pokojnik)
class PokojnikAdmin(admin.ModelAdmin):
    list_display = ("__str__", "grob", "datum_rodjenja", "datum_smrti")
    search_fields = ("ime", "prezime", "grob__naziv", "grob__plocica__kod")
    list_select_related = ("grob__plocica",)
    raw_id_fields = ("grob", "profilna_slika")
    inlines = [SrodnikInline, MedijInline]


@admin.register(Srodnik)
class SrodnikAdmin(admin.ModelAdmin):
    list_display = ("__str__", "pokojnik", "pristanak_na_prikaz")
    list_select_related = ("pokojnik", "povezani_pokojnik")  # __str__ ispisuje povezanog pokojnika
    list_filter = ("vrsta_srodstva", "pristanak_na_prikaz")
    search_fields = ("ime_i_prezime", "pokojnik__ime", "pokojnik__prezime")
    raw_id_fields = ("pokojnik", "povezani_pokojnik")


@admin.register(IzvozGroba)
class IzvozGrobaAdmin(admin.ModelAdmin):
    """Samo pregled i preuzimanje. Izvoz nastaje akcijom na popisu grobova."""

    list_display = ("grob", "status", "zatrazio", "stvoreno", "zavrseno", "velicina", "preuzimanje")
    list_filter = ("status",)
    list_select_related = ("grob__plocica", "zatrazio")
    search_fields = ("grob__plocica__kod", "grob__naziv")
    fields = ("grob", "status", "zatrazio", "stvoreno", "zavrseno", "velicina", "poruka_greske", "preuzimanje")
    readonly_fields = fields

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    @admin.display(description=_("veličina"), ordering="velicina_bajtova")
    def velicina(self, obj):
        return filesizeformat(obj.velicina_bajtova) if obj.velicina_bajtova else "–"

    @admin.display(description=_("preuzimanje"))
    def preuzimanje(self, obj):
        if obj.status != IzvozGroba.Status.GOTOV or not obj.datoteka:
            return "–"
        # Svako otvaranje stranice daje novi link koji vrijedi 24 sata.
        return format_html(
            '<a href="{}">{}</a> <span class="help">{}</span>',
            potpisani_link(obj.datoteka),
            gettext("Preuzmi ZIP"),
            gettext("(link vrijedi 24 sata)"),
        )

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        if obj.datoteka:
            default_storage.delete(obj.datoteka)

    def delete_queryset(self, request, queryset):
        datoteke = [ime for ime in queryset.values_list("datoteka", flat=True) if ime]
        super().delete_queryset(request, queryset)
        for ime in datoteke:
            default_storage.delete(ime)
