"""Javne adrese knjige sjećanja i prijava sadržaja, ispod /g/<KOD>/<pokojnik_id>/.

Moraju biti ispod adrese groba, jer se kolačić pristupa šalje samo na /g/<KOD>/.
"""

from django.urls import re_path

from pristup.urls import KOD, POKOJNIK

from . import views

app_name = "knjiga"

urlpatterns = [
    re_path(rf"^g/{KOD}/{POKOJNIK}/knjiga/$", views.nova_poruka, name="nova_poruka"),
]
