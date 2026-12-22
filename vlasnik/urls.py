from django.urls import path, re_path

from knjiga import vlasnik as knjiga
from mediji import vlasnik as mediji
from pristup.urls import KOD

from . import pokojnici, views, zahtjevi

app_name = "vlasnik"

ID = r"(?P<pokojnik_id>[0-9]{1,9})"
SRODNIK = r"(?P<srodnik_id>[0-9]{1,9})"
ZAHTJEV = r"(?P<zahtjev_id>[0-9]{1,9})"
PORUKA = r"(?P<poruka_id>[0-9]{1,9})"
MEDIJ = r"(?P<medij_id>[0-9]{1,9})"

urlpatterns = [
    path("", views.popis, name="popis"),
    path("prijava/", views.prijava, name="prijava"),
    path("prijava/poslano/", views.prijava_poslano, name="prijava_poslano"),
    path("potvrda/", views.potvrda, name="potvrda"),
    path("odjava/", views.odjava, name="odjava"),
    # Sve ispod /vlasnik/<KOD>/ prolazi kroz dekorator vlasnik_groba (tuđi grob = 404).
    # Svaki novi URL dodaj i na popis u testu dozvola (vlasnik/tests.py).
    re_path(rf"^{KOD}/$", pokojnici.grob, name="grob"),
    re_path(rf"^{KOD}/pokojnik/novi/$", pokojnici.pokojnik_novi, name="pokojnik_novi"),
    re_path(rf"^{KOD}/pokojnik/{ID}/$", pokojnici.pokojnik, name="pokojnik"),
    re_path(rf"^{KOD}/pokojnik/{ID}/obrisi/$", pokojnici.pokojnik_obrisi, name="pokojnik_obrisi"),
    re_path(rf"^{KOD}/pokojnik/{ID}/pomakni/$", pokojnici.pokojnik_pomakni, name="pokojnik_pomakni"),
    re_path(rf"^{KOD}/pokojnik/{ID}/srodnik/novi/$", pokojnici.srodnik_novi, name="srodnik_novi"),
    re_path(rf"^{KOD}/srodnik/{SRODNIK}/obrisi/$", pokojnici.srodnik_obrisi, name="srodnik_obrisi"),
    re_path(rf"^{KOD}/srodnik/{SRODNIK}/pomakni/$", pokojnici.srodnik_pomakni, name="srodnik_pomakni"),
    re_path(rf"^{KOD}/postavke/$", views.postavke, name="postavke"),
    re_path(rf"^{KOD}/postavke/naziv/$", views.postavke_naziv, name="postavke_naziv"),
    re_path(rf"^{KOD}/postavke/lozinka/$", views.postavke_lozinka, name="postavke_lozinka"),
    re_path(rf"^{KOD}/postavke/odjavi-uredjaje/$", views.odjavi_uredjaje, name="odjavi_uredjaje"),
    re_path(rf"^{KOD}/postavke/javni-prikaz/$", views.javni_prikaz, name="javni_prikaz"),
    re_path(rf"^{KOD}/postavke/obiteljski-link/ponisti/$", views.ponisti_obiteljski_link, name="ponisti_obiteljski_link"),
    re_path(rf"^{KOD}/zahtjevi/$", zahtjevi.zahtjevi, name="zahtjevi"),
    re_path(rf"^{KOD}/zahtjevi/{ZAHTJEV}/odobri/$", zahtjevi.zahtjev_odobri, name="zahtjev_odobri"),
    re_path(rf"^{KOD}/zahtjevi/{ZAHTJEV}/odbij/$", zahtjevi.zahtjev_odbij, name="zahtjev_odbij"),
    re_path(rf"^{KOD}/knjiga/$", knjiga.knjiga, name="knjiga"),
    re_path(rf"^{KOD}/knjiga/{PORUKA}/odobri/$", knjiga.poruka_odobri, name="poruka_odobri"),
    re_path(rf"^{KOD}/knjiga/{PORUKA}/odbij/$", knjiga.poruka_odbij, name="poruka_odbij"),
    re_path(rf"^{KOD}/knjiga/{PORUKA}/ukloni/$", knjiga.poruka_ukloni, name="poruka_ukloni"),
    # Mediji (P-28, P-31): pogledi su u mediji/vlasnik.py.
    re_path(rf"^{KOD}/pokojnik/{ID}/mediji/$", mediji.popis, name="mediji"),
    re_path(rf"^{KOD}/mediji/priprema/$", mediji.priprema, name="mediji_priprema"),
    re_path(rf"^{KOD}/mediji/{MEDIJ}/poslano/$", mediji.poslano, name="medij_poslano"),
    re_path(rf"^{KOD}/mediji/{MEDIJ}/$", mediji.redak, name="medij_redak"),
    re_path(rf"^{KOD}/mediji/{MEDIJ}/opis/$", mediji.opis, name="medij_opis"),
    re_path(rf"^{KOD}/mediji/{MEDIJ}/pomakni/$", mediji.pomakni, name="medij_pomakni"),
    re_path(rf"^{KOD}/mediji/{MEDIJ}/profilna/$", mediji.profilna, name="medij_profilna"),
    re_path(rf"^{KOD}/mediji/{MEDIJ}/obrisi/$", mediji.obrisi, name="medij_obrisi"),
]
