"""Glavni URL-ovi projekta: koja adresa vodi na koji pogled."""

from functools import partial

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views import defaults
from django.views.decorators.csp import csp_override

from config.csp import politika_stranice_greske

from jezgra import izvoz
from jezgra import views as jezgra

urlpatterns = [
    path("", jezgra.pocetna, name="pocetna"),
    path("htmx-proba/", jezgra.htmx_proba, name="htmx_proba"),
    path("robots.txt", jezgra.robots_txt, name="robots_txt"),
    # Prije admin.site.urls: prijava u admin s ograničenjem pokušaja (sigurnosni pregled, S-2).
    path("admin/login/", jezgra.prijava_administratora, name="prijava_administratora"),
    path("admin/", admin.site.urls),
    path("vlasnik/", include("vlasnik.urls")),
    path("aktivacija/", include("aktivacija.urls")),
    path("mediji/", include("mediji.urls")),
    path("", include("pristup.urls")),
    path("", include("knjiga.urls")),
    path("partner/", include("partneri.urls")),
    path("demo/", include("demo_ulaz.urls")),  # samo uz DEMO_ULAZ=True, inače 404
    path("izvozi/<str:potpis>/", izvoz.preuzmi, name="preuzmi_izvoz"),
]

# Vlastite stranice grešaka (P-38). Predložak 500 ne koristi bazu ni base.html.
handler404 = partial(defaults.page_not_found, template_name="greske/404.html")
# Stranica 500 ima vlastite stilove (ne učitava CSS), pa joj CSP dopušta umetnute stilove (S-10).
handler500 = csp_override(politika_stranice_greske(settings.SECURE_CSP))(
    partial(defaults.server_error, template_name="greske/500.html")
)
