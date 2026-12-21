# Predlošci

Ugovor između pogleda (Python) i predloška (HTML). Karlo smije mijenjati izgled
predloška, ali **ne smije izgubiti** varijable, `{% csrf_token %}`, `name`
atribute polja ni `hx-*` atribute navedene ovdje. Ako predlošku treba novi
podatak, otvori issue s oznakom `petar`.

Svaki korak koji dodaje predložak dopunjuje ovu tablicu.

| Predložak | Pogled | URL | Varijable | Napomene |
|---|---|---|---|---|
| `base.html` | – | – | `csrf_token` (automatski) | Blokovi `naslov` i `sadrzaj`. Na `<body>` mora ostati `hx-headers` s CSRF tokenom, a u `<head>` oznake `<meta name="robots" content="noindex, nofollow">` i `<meta name="referrer" content="same-origin">` (P-15). |
| `javno/pocetna.html` | `jezgra.views.pocetna` | `/` | – | Probna stranica. Gumb ima `hx-post`, `hx-target="#htmx-odgovor"`, `hx-swap`. |
| `javno/_htmx_proba.html` | `jezgra.views.htmx_proba` | `/htmx-proba/` (POST) | – | Komad HTML-a koji HTMX umeće u `#htmx-odgovor`. |
| `aktivacija/unos_koda.html` | `pristup.views.grob` (GET) i `aktivacija.views.unos_koda` (POST) | `/g/<KOD>/` i `/aktivacija/<KOD>/` | `kod` (str), `forma` (polje `aktivacijski_kod`), `korak` (1), `ukupno_koraka` (4) | Korak 1 čarobnjaka. Prikazuje se za **nepostojeću, neaktiviranu i već aktiviranu** pločicu, uvijek jednako, i ne smije prikazati ništa drugo o pločici. Forma: `method="post"`, `action="{% url 'aktivacija:unos_koda' kod=kod %}"`, `{% csrf_token %}`, `name="aktivacijski_kod"`, `autocomplete="off"`. Stanja: prazno; pogrešan kod (`forma.aktivacijski_kod.errors`). Nakon previše pokušaja prikazuje se `greske/zakljucano.html`. |
| `aktivacija/korak_grob.html` | `aktivacija.views.korak_grob` | `/aktivacija/<KOD>/grob/` | `kod`, `forma` (GrobForm), `korak` (2), `ukupno_koraka` | Polja (`name`): `naziv`, `oznaka_grobnog_mjesta`, `vlasnik_ime`, `email`, `lozinka`, `lozinka2`. Svako polje ima `label`, `help_text` i `errors`. Oznaka polja `email` mora ostati točno „E-mail osobe koja će voditi profil” (odluka 19). Forma: POST na istu adresu, `{% csrf_token %}`. Lozinke se nakon greške ne vraćaju u polja. |
| `aktivacija/korak_pokojnik.html` | `aktivacija.views.korak_pokojnik` | `/aktivacija/<KOD>/pokojnik/` | `kod`, `grob`, `forma` (PokojnikForm), `korak` (3), `ukupno_koraka` | Polja: `ime`, `prezime`, `datum_rodjenja`, `datum_smrti` (oba `type="date"`, neobavezna), `biografija` (neobavezna). Greške: datum u budućnosti, smrt prije rođenja. |
| `aktivacija/korak_slike.html` | `aktivacija.views.korak_slike` | `/aktivacija/<KOD>/slike/` | `kod`, `grob`, `pokojnik` (ili `None`), `korak` (4), `ukupno_koraka` | Zasad samo link „Preskoči, dodat ću kasnije” na `{% url 'aktivacija:gotovo' kod=kod %}`. Gumb za dodavanje slika dolazi u P-28. |
| `aktivacija/gotovo.html` | `aktivacija.views.gotovo` | `/aktivacija/<KOD>/gotovo/` | `kod`, `grob`, `email` (str), `prijavljen` (bool) | Završni ekran. Link „Uredi sadržaj” prikazuje se samo kad je `prijavljen` (osoba s već postojećim računom nije prijavljena, nego dobiva e-mail). |
| `aktivacija/_forma_polja.html` | uključuju ga `korak_grob.html` i `korak_pokojnik.html` | – | `forma` | Privremeni ispis svih polja forme (oznaka, polje, pomoćni tekst, greške). Smije se zamijeniti komponentom `_polje.html`, uz iste `name` atribute. |
| `emailovi/aktivacija.txt` | `aktivacija.views.posalji_dobrodoslicu` | e-mail | `naziv_groba`, `link_groba`, `link_prijave` | Obični tekst. Ne sadrži lozinku groba ni aktivacijski kod. |
| `javno/zakljucano.html` | `pristup.views.zakljucani_ekran` (poziva se iz `grob` i `profil`) | `/g/<KOD>/` i `/g/<KOD>/<pokojnik_id>/`, dok posjetitelj nema pristup | `naziv_groba` (str), `naziv_partnera` (str), `kod` (str), `forma` (polje `lozinka`), `url_zahtjeva` (str ili `None`) | Forma: `method="post"` na istu adresu, `{% csrf_token %}`, `name="lozinka"`. **Smije prikazati samo naziv groba i naziv partnera**: bez imena pokojnika, datuma i slika (zato pogled ne šalje objekt `grob`). Stanja: prvi dolazak; pogrešna lozinka (`forma.lozinka.errors`); s linkom „Zatraži pristup” ili bez njega (`url_zahtjeva` je `None` do P-24). Nakon previše pogrešnih pokušaja umjesto ovog predloška prikazuje se `greske/zakljucano.html`. |
| `greske/zakljucano.html` | `pristup.views.zakljucani_ekran` | POST lozinke nakon previše pogrešnih pokušaja (status 429) | `cekanje` (str, npr. „15 min”, „60 min” ili „24 h”) | Poruka „Previše pokušaja. Pokušajte ponovno za {{ cekanje }}.” **Ne smije prikazati ništa o grobu ni pločici.** Koriste ga lozinka groba i unos aktivacijskog koda. |
| `javno/grob.html` | `pristup.views.grob` | `/g/<KOD>/` | `grob` (Grob), `kod` (str), `pokojnici` (lista Pokojnik) | Popis pokojnika s linkovima `{% url 'pristup:profil' kod=kod pokojnik_id=pokojnik.pk %}`. Prikazuje se tek kad posjetitelj ima pristup. Stanja: 2 ili više pokojnika; nijedan pokojnik (poruka). Grob s točno jednim pokojnikom ne dolazi ovamo, nego pogled odmah otvara profil. `grob.oznaka_grobnog_mjesta` se **nikad** ne prikazuje. |
| `javno/profil.html` | `pristup.views.profil` | `/g/<KOD>/<pokojnik_id>/` | `grob` (Grob), `kod` (str), `pokojnik` (Pokojnik), `ima_popis_pokojnika` (bool), `srodnici` (lista rječnika s ključevima `srodstvo` (str), `ime` (str), `url` (str ili `None`)) | Ime, datumi, biografija (`|linebreaks`, bez `|safe`), odjeljak „Obitelj” i zasad prazni odjeljci za slike, video i knjigu sjećanja (P-31, P-33). Datum se piše `|date:"j. E Y."` (mjesec u genitivu: „5. studenoga 2020.”). Link natrag na grob samo kad je `ima_popis_pokojnika`. **`srodnici` su već filtrirani u pogledu**: živuća osoba bez pristanka ne dolazi do predloška, a za onu s pristankom postoje samo ime i srodstvo. Ne dodaji druge izvore podataka o obitelji. Stanja su popisana ispod tablice. |
| `vlasnik/prijava.html` | `vlasnik.views.prijava` | `/vlasnik/prijava/` | `forma` (polje `email`) | Forma: `method="post"`, `{% csrf_token %}`, `name="email"`. Stanja: prazna forma; neispravna adresa (`forma.email.errors`). |
| `vlasnik/prijava_poslano.html` | `vlasnik.views.prijava_poslano` | `/vlasnik/prijava/poslano/` | – | Poruka „Ako je adresa upisana u sustavu, poslali smo Vam link za prijavu.” **Ista je za postojeću i nepostojeću adresu i ne smije prikazati upisanu adresu.** |
| `vlasnik/potvrda.html` | `vlasnik.views.potvrda` | `/vlasnik/potvrda/?sesame=<token>` (link iz e-maila) | `link_ne_vrijedi` (bool), `token` (str) | Dva stanja: gumb „Prijavi me” (forma `method="post"`, `{% csrf_token %}`, skriveno polje `name="sesame"` s vrijednošću `token`); „Ovaj link više ne vrijedi” s linkom na novu prijavu. Prijava se događa tek klikom na gumb, jer programi za e-poštu znaju sami otvoriti link. |
| `vlasnik/popis.html` | `vlasnik.views.popis` | `/vlasnik/` (samo prijavljeni) | `grobovi` (lista Grob; svaki ima i `poruka_na_cekanju` (int) i `zahtjeva_na_cekanju` (int)), `user`, `messages` | Popis grobova prijavljenog korisnika s linkovima na stranicu groba i na postavke. Odjava je **POST forma** na `{% url 'vlasnik:odjava' %}` s `{% csrf_token %}`, nikad link. Stanja: bez grobova; jedan ili više; s porukama ili zahtjevima na čekanju. |
| `vlasnik/postavke.html` | `vlasnik.views.postavke` | `/vlasnik/<KOD>/postavke/` | `grob`, `kod`, `forma_naziv` (polje `naziv`), `forma_lozinka` (polja `lozinka`, `lozinka2`, `odjavi_uredjaje`), `messages` | Tri POST forme, svaka s `{% csrf_token %}`: `vlasnik:postavke_naziv`, `vlasnik:postavke_lozinka`, `vlasnik:odjavi_uredjaje`. Uključuje `_javni_prikaz.html`. `grob.vlasnik_ime` i `grob.oznaka_grobnog_mjesta` se **samo prikazuju**, bez polja za izmjenu (odluka 19). Stanja: greške u formama (odgovor ima status 400); poruka o uspjehu nakon radnje. |
| `vlasnik/_javni_prikaz.html` | `vlasnik.views.javni_prikaz` | `/vlasnik/<KOD>/postavke/javni-prikaz/` (POST) | `grob`, `kod`, `greska_javnog_prikaza` (str ili `None`) | HTMX dio. Obavezno: vanjski element s `id="javni-prikaz"`; na formi `hx-post`, `hx-target="#javni-prikaz"`, `hx-swap="outerHTML"`, `{% csrf_token %}`; skriveno polje `name="javni_prikaz"` (`da` ili `ne`); pri uključivanju kvačica `name="potvrda" value="da"`. Stanja: isključen (s kvačicom potvrde); uključen; greška jer potvrda nije označena. |
| `vlasnik/_poruke.html` | – | – | `messages` (automatski) | Djangove poruke nakon radnje („Lozinka je promijenjena.”). Kad Karlo u `base.html` doda prikaz poruka (D-16), ovaj dio se uklanja. |
| `emailovi/prijava.txt` | `vlasnik.prijava.zatrazi_link_za_prijavu` | e-mail | `link` (str), `minuta` (int) | Obični tekst (bez HTML-a), unutar `{% autoescape off %}`, da se link ne pokvari. |
| `javno/_knjiga.html` | uključuje ga `javno/profil.html` | `/g/<KOD>/<pokojnik_id>/` | `kod`, `pokojnik`, `knjiga` (rječnik: `poruke` = odobrene i neskrivene poruke od najnovije, `forma` = PorukaForm) | Knjiga sjećanja (P-33). `poruke` su već filtrirane u pogledu. Tekst poruke ide kroz `|linebreaksbr` i zadano escapiranje, **nikad** `|safe`. Uz svaku poruku je `_prijavi_link.html` s `poruka=poruka` (P-34). Uključuje `_knjiga_forma.html`. Stanja: bez poruka; s porukama. |
| `javno/_knjiga_forma.html` | `knjiga.views.nova_poruka` (HTMX odgovor) | `/g/<KOD>/<pokojnik_id>/knjiga/` (POST) | `kod`, `pokojnik`, `forma` (polja `ime_autora` do 100 znakova, `tekst` do 2000 znakova, mamac `web_stranica`), `poslano` (bool), `greska` (str ili `None`) | HTMX dio. Obavezno: vanjski element `id="knjiga-forma"`; forma s `method="post"`, `action` i `hx-post` na `{% url 'knjiga:nova_poruka' kod=kod pokojnik_id=pokojnik.pk %}`, `hx-target="#knjiga-forma"`, `hx-swap="outerHTML"`, `{% csrf_token %}`. Polje `web_stranica` mora ostati **skriveno** (atribut `hidden`), jer je zamka za robote. Stanja: prazna forma; greške polja (status 200 za HTMX); „Previše poruka” (`greska`); „Hvala. Poruka će biti vidljiva kad je obitelj odobri.” (`poslano`). |
| `javno/knjiga_poruka.html` | `knjiga.views.nova_poruka` (bez HTMX-a) | `/g/<KOD>/<pokojnik_id>/knjiga/` (POST) | kao `_knjiga_forma.html` | Cijela stranica za slanje bez JavaScripta: link natrag na profil i `_knjiga_forma.html`. Greške forme imaju status 400, a previše poruka prikazuje `greske/zakljucano.html` (429). |
| `vlasnik/knjiga.html` | `knjiga.vlasnik.knjiga` | `/vlasnik/<KOD>/knjiga/` | `grob`, `kod`, `na_cekanju` (poruke na čekanju, od najstarije), `odobrene` (od najnovije), `vise_pokojnika` (bool) | Dva popisa, svaka poruka kroz `_poruka_redak.html`. Poruke koje smo sakrili nakon prijave ne dolaze do predloška. Vlasnik **ne vidi prijave** ni tko je prijavio. Stanja: nema poruka; poruke na čekanju; objavljene poruke. |
| `vlasnik/_poruka_redak.html` | `knjiga.vlasnik.poruka_odobri`, `poruka_odbij`, `poruka_ukloni` (HTMX odgovor) | `/vlasnik/<KOD>/knjiga/<poruka_id>/odobri/`, `.../odbij/`, `.../ukloni/` (POST) | `poruka`, `kod`, `vise_pokojnika` | HTMX dio. Obavezno: vanjski element `id="poruka-<pk>"`; svaka forma s `method="post"`, `action`, `hx-post`, `hx-target="#poruka-<pk>"`, `hx-swap="outerHTML"` i `{% csrf_token %}`. Stanja: na čekanju (Odobri, Odbij); objavljena (Ukloni); odbijena ili uklonjena (samo tekst). Bez HTMX-a gumbi vraćaju na `vlasnik/knjiga.html`. |
| `emailovi/nova_poruka.txt` | `knjiga.views.obavijesti_vlasnika` | e-mail kontaktu za prijavu | `naziv_groba`, `pokojnik` (str), `ime_autora`, `pocetak_poruke` (skraćuje se na 200 znakova), `link` (na `/vlasnik/<KOD>/knjiga/`) | Obični tekst, unutar `{% autoescape off %}`. Šalje se najviše jednom na sat po grobu. |
| `javno/_prijavi_link.html` | uključuju ga `javno/profil.html`, `javno/_knjiga.html`, a za slike i video `javno/_galerija.html` i `javno/_video.html` | – | `kod`, `pokojnik` (iz konteksta profila) i najviše jedno od: `medij` (Medij), `poruka` (PorukaSjecanja) | Link „Prijavi” (P-34) na `{% url 'knjiga:prijava' %}` s `?medij=<id>` ili `?poruka=<id>`; bez njih prijavljuje se profil. Uključivanje: `{% include "javno/_prijavi_link.html" with medij=medij %}`. |
| `javno/prijava.html` | `knjiga.views.prijava` | `/g/<KOD>/<pokojnik_id>/prijavi/?medij=<id>` ili `?poruka=<id>` | `kod`, `pokojnik`, `medij` (ili `None`), `poruka` (ili `None`), `forma` (polja `razlog` (radio), `opis`, `email_prijavitelja`, mamac `web_stranica`), `url_forme` (str) | Forma `method="post"` na `url_forme`, `{% csrf_token %}`. Polje `web_stranica` ostaje skriveno. Tekst mora reći da prijavu čitamo mi, a ne obitelj, i da odgovaramo u roku od 7 dana. Medij ili poruka koje posjetitelj ne vidi daju 404. Bez pristupa grobu prikazuje se zaključani ekran. Stanja: prijava profila, slike, videa, poruke; greške (status 400); previše prijava (`greske/zakljucano.html`, 429). |
| `javno/prijava_poslana.html` | `knjiga.views.prijava_poslana` | `/g/<KOD>/<pokojnik_id>/prijavi/poslano/` | `kod`, `pokojnik` | Potvrda nakon slanja (Post/Redirect/Get) i link natrag na profil. |
| `emailovi/nova_prijava.txt` | `knjiga.views._obavijesti_nas` | e-mail na `PRIJAVE_EMAIL` | `prijava` (PrijavaSadrzaja), `link` (na prijavu u adminu) | Obični tekst. Ne ide vlasniku. Ne sadrži e-mail prijavitelja (on je samo u adminu). |
| `admin/partneri/izvjestaj.html` | `partneri.admin.MjesecniIzvjestajAdmin.izvjestaj` | `/admin/partneri/mjesecniizvjestaj/?partner=<id>&godina=<g>&mjesec=<m>` (dodaj `&csv=1` za CSV) | `forma` (IzvjestajForm: `partner`, `godina`, `mjesec`), `izvjestaj` (ili `None`: `partner`, `godina`, `mjesec`, `broj`, `ukupno`, `postotak`, `udio_partnera`, `nama`, `dodatni_pokojnici`, `pocetak`, `aktivirane`), `url_csv` | Samo osoblje (`is_staff`). Admin predložak, Karlo ga ne mora dizajnirati. GET forma. CSV: UTF-8 s BOM-om, razdjelnik `;`, decimalni zarez. |
| `partner/pregled.html` | `partneri.views.pregled` | `/partner/` (samo korisnik s `partner`; ostali 404) | `partner` (Partner prijavljenog korisnika), `na_zalihi`, `aktivirane`, `ukupno` (int), `mjeseci` (lista rječnika: `godina`, `mjesec`, `pocetak`, `broj`; zadnjih 12 mjeseci od najnovijeg), `ima_grobove` (bool), `user` | Tri broja i tablica aktivacija; svaki mjesec vodi na `{% url 'partneri:izvjestaj' godina=m.godina mjesec=m.mjesec %}`. Link „Moji grobovi” samo kad je `ima_grobove` (partner koji je i kontakt za prijavu groba). Odjava je POST forma na `vlasnik:odjava`. **Partner ne vidi profile, imena pokojnika ni e-mailove kontakata.** Korisnika partnera stvaraš u adminu: *Korisnici → Dodaj*, e-mail i partner; prijavljuje se istim linkom na `/vlasnik/prijava/`. |
| `partner/izvjestaj.html` | `partneri.views.izvjestaj` | `/partner/izvjestaj/<godina>/<mjesec>/` (CSV: `.../csv/`) | `izvjestaj` (isti objekt kao u adminu: `partner`, `godina`, `mjesec`, `pocetak`, `broj`, `ukupno`, `postotak`, `udio_partnera`, `nama`, `dodatni_pokojnici`, `aktivirane`) | Za svaku pločicu smiju se prikazati samo kod, datum, naziv groba, oznaka grobnog mjesta, serija i cijena. Link „Preuzmi CSV” na `{% url 'partneri:izvjestaj_csv' godina=... mjesec=... %}`. Stanja: mjesec bez aktivacija; s aktivacijama. |
| `greske/404.html` | `django.views.defaults.page_not_found` (`handler404` u `config/urls.py`) | svaka nepostojeća adresa i tuđi grob ili pregled (uz `DEBUG=False`) | `request_path` (automatski) | Ne prikazuje `exception` ni ništa o grobu, jer je isti odgovor za tuđe i nepostojeće. Lokalno se vidi samo uz `DEBUG=False`. |
| `greske/500.html` | `django.views.defaults.server_error` (`handler500`) | greška na poslužitelju | **nema varijabli** | Samostalna stranica, **ne nasljeđuje `base.html`** i ne učitava statičke datoteke ni bazu, jer se prikazuje i kad one ne rade. Stilovi samo u `style` atributima. |

Konvencija: predlošci čije ime počinje s `_` su **dijelovi** (*partials*) koji se
umeću u druge predloške ili ih vraća HTMX, a nisu cijele stranice.

Adrese groba: kanonski oblik je `/g/<KOD>/` (malo `g`, kod velikim slovima, kosa
crta na kraju). Svi ostali zapisi (`/G/K7M4QX` iz QR koda, mala slova) sami se
preusmjeravaju na kanonski oblik, pa u predlošcima uvijek koristi `{% url %}`.

## Stanja javnog dijela koja dizajn mora pokriti (P-14)

Sva se mogu izazvati lokalno naredbom `python manage.py napravi_probni_grob`
(lozinka oba groba je `demo123`; naredba radi samo uz `DEBUG=True` i može se
pokretati više puta).

| Stanje | Gdje se vidi |
|---|---|
| Zaključani ekran, prvi dolazak | `/g/PRB234/` u privatnom prozoru preglednika |
| Pogrešna lozinka | upiši krivu lozinku |
| Previše pokušaja (`greske/zakljucano.html`) | šest puta upiši krivu lozinku; blokada traje 15 minuta, a prekida je `python manage.py shell -c "from pristup.models import NeuspjeliPokusaj as N; N.objects.all().delete()"` |
| Grob s više pokojnika (popis) | `/g/PRB234/` nakon lozinke |
| Grob s jednim pokojnikom (odmah profil, bez linka natrag) | `/g/PRB345/` |
| Profil s biografijom, oba datuma i srodnicima | Marija Probić |
| Profil bez biografije, bez datuma rođenja, s jednim srodnikom | Josip Probić |
| Srodnik s vlastitim profilom u istom grobu (link) | Marija → suprug Josip |
| Srodnik s profilom u drugom grobu (link vodi na drugi grob) | Marija → brat Ivan Primjerić |
| Živuća osoba s pristankom (samo ime, bez linka) | Marija → unuka Ana Probić |
| Živuća osoba bez pristanka (ne smije se vidjeti ni u izvornom HTML-u) | Marko Probić postoji u bazi, ali ne i na stranici |
| Neaktivirana ili nepostojeća pločica | `/g/ZZZZZ9/` |
| Grob bez ijednog pokojnika | obriši pokojnike probnog groba u adminu, a zatim ih vrati s `python manage.py napravi_probni_grob --ponovno` |

Sve osobe u probnom grobu su izmišljene.

## Čarobnjak za aktivaciju (P-18 do P-20)

Svi koraci dobivaju `korak` i `ukupno_koraka` za prikaz „Korak X od 4”.

Kako lokalno doći do neaktivirane pločice i aktivacijskog koda: u adminu
(`/admin/`) dodaj partnera, zatim *Serije pločica → Dodaj*. Odmah se preuzima
ZIP s datotekom `kodovi.csv` (stupci `kod`, `aktivacijski_kod`, `link`). Otvori
`/g/<kod>/` i upiši aktivacijski kod. Ti kodovi vrijede samo u tvojoj lokalnoj
bazi; ZIP ne ide u Git.

| Stanje | Kako ga izazvati |
|---|---|
| Korak 1, pogrešan kod | upiši bilo kojih 8 znakova |
| Previše pokušaja (blokada 60 min) | šest pogrešnih kodova zaredom |
| Korak 2, greške | lozinka kraća od 6 znakova; različite lozinke; neispravan e-mail; prazno polje |
| Korak 3, greške | datum smrti prije datuma rođenja; datum u budućnosti |
| Korak 4 | zasad samo „Preskoči” |
| Gotovo, prijavljen | aktivacija s novom e-mail adresom |
| Gotovo, bez prijave | aktivacija s adresom koja već ima račun (npr. `proba@example.com` nakon `napravi_probni_grob`) |
