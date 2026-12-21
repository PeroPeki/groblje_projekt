from django.urls import re_path

from . import views

app_name = "partneri"

MJESEC = r"(?P<godina>[0-9]{4})/(?P<mjesec>[0-9]{1,2})"

urlpatterns = [
    re_path(r"^$", views.pregled, name="pregled"),
    re_path(rf"^izvjestaj/{MJESEC}/$", views.izvjestaj, name="izvjestaj"),
    re_path(rf"^izvjestaj/{MJESEC}/csv/$", views.izvjestaj_csv, name="izvjestaj_csv"),
]
