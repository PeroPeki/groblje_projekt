from django.urls import path

from . import views

app_name = "demo_ulaz"

urlpatterns = [
    path("", views.ulaz, name="ulaz"),
    path("vlasnik/", views.udji_vlasnik, name="vlasnik"),
    path("partner/", views.udji_partner, name="partner"),
]
