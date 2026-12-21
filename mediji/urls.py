"""Adrese medija izvan vlasničkog dijela: upload iz čarobnjaka i lokalna
pohrana (samo razvoj). Vlasničke adrese medija su u vlasnik/urls.py."""

from django.urls import path, re_path

from pristup.urls import KOD

from . import upload, views

MEDIJ = r"(?P<medij_id>[0-9]{1,9})"

app_name = "mediji"

urlpatterns = [
    path("datoteka/<str:potpis>/", views.lokalna_datoteka, name="lokalna_datoteka"),
    path("prijem/<int:medij_id>/<str:token>/", upload.lokalni_prijem, name="lokalni_prijem"),
    re_path(rf"^aktivacija/{KOD}/priprema/$", views.carobnjak_priprema, name="carobnjak_priprema"),
    re_path(rf"^aktivacija/{KOD}/{MEDIJ}/poslano/$", views.carobnjak_poslano, name="carobnjak_poslano"),
]
