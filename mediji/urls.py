"""Adrese medija izvan vlasničkog dijela: lokalna pohrana (samo razvoj)."""

from django.urls import path

from . import views

app_name = "mediji"

urlpatterns = [
    path("datoteka/<str:potpis>/", views.lokalna_datoteka, name="lokalna_datoteka"),
]
