"""Glavni URL-ovi projekta: koja adresa vodi na koji pogled."""

from django.contrib import admin
from django.urls import include, path

from jezgra import views as jezgra

urlpatterns = [
    path("", jezgra.pocetna, name="pocetna"),
    path("htmx-proba/", jezgra.htmx_proba, name="htmx_proba"),
    path("robots.txt", jezgra.robots_txt, name="robots_txt"),
    path("admin/", admin.site.urls),
    path("vlasnik/", include("vlasnik.urls")),
    path("aktivacija/", include("aktivacija.urls")),
    path("mediji/", include("mediji.urls")),
    path("", include("pristup.urls")),
]
