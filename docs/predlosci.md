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
| `aktivacija/korak_slike.html` | `aktivacija.views.korak_slike` | `/aktivacija/<KOD>/slike/` | `kod`, `grob`, `pokojnik` (ili `None`), `korak` (4), `ukupno_koraka` | Kad `pokojnik` postoji, uključuje `mediji/_upload.html` s `priprema_url` = `{% url 'mediji:carobnjak_priprema' kod=kod %}` (ista dozvola kao ovaj korak, pa radi i bez prijave). Link „Gotovo, dalje” na `{% url 'aktivacija:gotovo' kod=kod %}`. |
| `aktivacija/gotovo.html` | `aktivacija.views.gotovo` | `/aktivacija/<KOD>/gotovo/` | `kod`, `grob`, `email` (str), `prijavljen` (bool) | Završni ekran. Link „Uredi sadržaj” prikazuje se samo kad je `prijavljen` (osoba s već postojećim računom nije prijavljena, nego dobiva e-mail). |
| `aktivacija/_forma_polja.html` | uključuju ga `korak_grob.html` i `korak_pokojnik.html` | – | `forma` | Privremeni ispis svih polja forme (oznaka, polje, pomoćni tekst, greške). Smije se zamijeniti komponentom `_polje.html`, uz iste `name` atribute. |
| `emailovi/aktivacija.txt` | `aktivacija.views.posalji_dobrodoslicu` | e-mail | `naziv_groba`, `link_groba`, `link_prijave` | Obični tekst. Ne sadrži lozinku groba ni aktivacijski kod. |
| `javno/zakljucano.html` | `pristup.views.zakljucani_ekran` (poziva se iz `grob` i `profil`) | `/g/<KOD>/` i `/g/<KOD>/<pokojnik_id>/`, dok posjetitelj nema pristup | `naziv_groba` (str), `naziv_partnera` (str), `kod` (str), `forma` (polje `lozinka`), `url_zahtjeva` (str ili `None`) | Forma: `method="post"` na istu adresu, `{% csrf_token %}`, `name="lozinka"`. **Smije prikazati samo naziv groba i naziv partnera**: bez imena pokojnika, datuma i slika (zato pogled ne šalje objekt `grob`). Stanja: prvi dolazak; pogrešna lozinka (`forma.lozinka.errors`); s linkom „Zatraži pristup” ili bez njega (`url_zahtjeva` je `None` do P-24). Nakon previše pogrešnih pokušaja umjesto ovog predloška prikazuje se `greske/zakljucano.html`. |
| `greske/zakljucano.html` | `pristup.views.zakljucani_ekran` | POST lozinke nakon previše pogrešnih pokušaja (status 429) | `cekanje` (str, npr. „15 min”, „60 min” ili „24 h”) | Poruka „Previše pokušaja. Pokušajte ponovno za {{ cekanje }}.” **Ne smije prikazati ništa o grobu ni pločici.** Koriste ga lozinka groba i unos aktivacijskog koda. |
| `javno/grob.html` | `pristup.views.grob` | `/g/<KOD>/` | `grob` (Grob), `kod` (str), `pokojnici` (lista Pokojnik) | Popis pokojnika s linkovima `{% url 'pristup:profil' kod=kod pokojnik_id=pokojnik.pk %}`. Prikazuje se tek kad posjetitelj ima pristup. Stanja: 2 ili više pokojnika; nijedan pokojnik (poruka). Grob s točno jednim pokojnikom ne dolazi ovamo, nego pogled odmah otvara profil. `grob.oznaka_grobnog_mjesta` se **nikad** ne prikazuje. |
| `javno/profil.html` | `pristup.views.profil` | `/g/<KOD>/<pokojnik_id>/` | `grob` (Grob), `kod` (str), `pokojnik` (Pokojnik), `ima_popis_pokojnika` (bool), `srodnici` (lista rječnika s ključevima `srodstvo` (str), `ime` (str), `url` (str ili `None`)) | Uz to `slike` i `videi` (liste Medij) i `profilna_slika` (Medij ili `None`), već filtrirani u pogledu: samo gotovi i neskriveni (P-31). Ime, datumi, biografija (`|linebreaks`, bez `|safe`), odjeljak „Obitelj”, galerija (`_galerija.html`), video (`_video.html`) i zasad prazna knjiga sjećanja (P-33). Profilna slika još nije u predlošku: `profilna_slika.slicica.url`. Datum se piše `|date:"j. E Y."` (mjesec u genitivu: „5. studenoga 2020.”). Link natrag na grob samo kad je `ima_popis_pokojnika`. **`srodnici` su već filtrirani u pogledu**: živuća osoba bez pristanka ne dolazi do predloška, a za onu s pristankom postoje samo ime i srodstvo. Ne dodaji druge izvore podataka o obitelji. Stanja su popisana ispod tablice. |
| `vlasnik/prijava.html` | `vlasnik.views.prijava` | `/vlasnik/prijava/` | `forma` (polje `email`) | Forma: `method="post"`, `{% csrf_token %}`, `name="email"`. Stanja: prazna forma; neispravna adresa (`forma.email.errors`). |
| `vlasnik/prijava_poslano.html` | `vlasnik.views.prijava_poslano` | `/vlasnik/prijava/poslano/` | – | Poruka „Ako je adresa upisana u sustavu, poslali smo Vam link za prijavu.” **Ista je za postojeću i nepostojeću adresu i ne smije prikazati upisanu adresu.** |
| `vlasnik/potvrda.html` | `vlasnik.views.potvrda` | `/vlasnik/potvrda/?sesame=<token>` (link iz e-maila) | `link_ne_vrijedi` (bool), `token` (str) | Dva stanja: gumb „Prijavi me” (forma `method="post"`, `{% csrf_token %}`, skriveno polje `name="sesame"` s vrijednošću `token`); „Ovaj link više ne vrijedi” s linkom na novu prijavu. Prijava se događa tek klikom na gumb, jer programi za e-poštu znaju sami otvoriti link. |
| `vlasnik/popis.html` | `vlasnik.views.popis` | `/vlasnik/` (samo prijavljeni) | `grobovi` (lista Grob; svaki ima i `poruka_na_cekanju` (int) i `zahtjeva_na_cekanju` (int)), `user`, `messages` | Popis grobova prijavljenog korisnika s linkovima na stranicu groba i na postavke. Odjava je **POST forma** na `{% url 'vlasnik:odjava' %}` s `{% csrf_token %}`, nikad link. Stanja: bez grobova; jedan ili više; s porukama ili zahtjevima na čekanju. |
| `vlasnik/postavke.html` | `vlasnik.views.postavke` | `/vlasnik/<KOD>/postavke/` | `grob`, `kod`, `forma_naziv` (polje `naziv`), `forma_lozinka` (polja `lozinka`, `lozinka2`, `odjavi_uredjaje`), `messages` | Tri POST forme, svaka s `{% csrf_token %}`: `vlasnik:postavke_naziv`, `vlasnik:postavke_lozinka`, `vlasnik:odjavi_uredjaje`. Uključuje `_javni_prikaz.html`. `grob.vlasnik_ime` i `grob.oznaka_grobnog_mjesta` se **samo prikazuju**, bez polja za izmjenu (odluka 19). Stanja: greške u formama (odgovor ima status 400); poruka o uspjehu nakon radnje. |
| `vlasnik/_javni_prikaz.html` | `vlasnik.views.javni_prikaz` | `/vlasnik/<KOD>/postavke/javni-prikaz/` (POST) | `grob`, `kod`, `greska_javnog_prikaza` (str ili `None`) | HTMX dio. Obavezno: vanjski element s `id="javni-prikaz"`; na formi `hx-post`, `hx-target="#javni-prikaz"`, `hx-swap="outerHTML"`, `{% csrf_token %}`; skriveno polje `name="javni_prikaz"` (`da` ili `ne`); pri uključivanju kvačica `name="potvrda" value="da"`. Stanja: isključen (s kvačicom potvrde); uključen; greška jer potvrda nije označena. |
| `vlasnik/_poruke.html` | – | – | `messages` (automatski) | Djangove poruke nakon radnje („Lozinka je promijenjena.”). Kad Karlo u `base.html` doda prikaz poruka (D-16), ovaj dio se uklanja. |
| `javno/_galerija.html` | dio `javno/profil.html` | – | `kod`, `pokojnik`, `slike` (lista Medij) | Sličice (`slika.slicica.url`, do 600 px) s linkom na veliki prikaz `{% url 'pristup:slika' kod=kod pokojnik_id=pokojnik.pk medij_id=slika.pk %}`. `alt` je opis slike ili „Slika N”. Stanja: nema slika (poruka); jedna ili više. |
| `javno/_video.html` | dio `javno/profil.html` | – | `videi` (lista Medij) | `<video controls playsinline preload="none" poster="{{ video.slicica.url }}">` sa `<source src="{{ video.datoteka.url }}" type="video/mp4">`. **`playsinline` i `preload="none"` moraju ostati.** Opis ispod videa. Stanja: nema videa; jedan ili više. |
| `javno/slika.html` | `pristup.views.slika` | `/g/<KOD>/<pokojnik_id>/slika/<id>/` | `grob`, `kod`, `pokojnik`, `slika` (Medij), `prethodna`, `sljedeca` (Medij ili `None`), `redni_broj`, `ukupno` (int) | Veliki prikaz (`slika.datoteka.url`, do 2048 px). „Prethodna” i „Sljedeća” su obični linkovi, rade bez JavaScripta; smiju se kasnije pretvoriti u prikaz preko stranice. Bez pristupa prikazuje se zaključani ekran, a tuđa, skrivena ili neobrađena slika je 404. |
| `mediji/_upload.html` | uključuju ga `vlasnik/mediji.html` i `aktivacija/korak_slike.html` | – | `priprema_url` (str), `pokojnik`, `csrf_token` | Gumb „Dodaj slike ili video” (`<input type="file" accept="image/*,video/*" multiple>` unutar `<label>`). `static/js/upload.js` traži element `[data-upload]` s atributima `data-priprema-url`, `data-pokojnik`, `data-csrf`, `data-tekst-priprema`, `data-tekst-slanje`, `data-tekst-obrada`, `data-tekst-greska`, `input[type=file]` unutar njega i `[data-upload-popis]` (popis u koji upisuje napredak). **Te atribute ne mijenjaj**; skriptu ne diraj, stiliziraj samo elemente. Nakon svakog slanja skripta šalje događaj `medij-poslan` na `<body>`. |
| `vlasnik/mediji.html` | `mediji.vlasnik.popis` | `/vlasnik/<KOD>/pokojnik/<pokojnik_id>/mediji/` | `grob`, `kod`, `pokojnik`, `mediji` (lista Medij), `ima_u_obradi` (bool), `iskoristenost`, `messages` | Uključuje `mediji/_upload.html` (`priprema_url` = `vlasnik:mediji_priprema`) i `vlasnik/_mediji.html`. Link na ovu stranicu treba dodati na `vlasnik/pokojnik.html`. |
| `vlasnik/_mediji.html` | `mediji.vlasnik.popis` (HTMX), `pomakni`, `profilna` | isto | kao gore; `iskoristenost` ima `slika`, `max_slika`, `video_minuta`, `max_video_minuta`, `postotak_slika`, `postotak_videa`, `postotak_prostora` | Vanjski element `id="mediji"` s `hx-get` na istu adresu, `hx-swap="outerHTML"` i `hx-trigger="medij-poslan from:body"`, a dok ima medija u obradi i `every 5s`. Traka iskorištenosti („1 od 300 slika, 0 od 20 minuta videa”). Stanja: nema medija; čeka upload; u obradi; gotov; greška (`poruka_greske`); skriven (sakrio administrator: vlasnik ga vidi s napomenom, ali ga ne može vratiti). |
| `vlasnik/_medij_redak.html` | dio `_mediji.html`; vraća ga `mediji.vlasnik.opis` (HTMX) | – | `kod`, `medij`, `forma_opisa` i `spremljeno` (samo nakon spremanja opisa) | Forme (sve POST s `{% csrf_token %}`, rade i bez HTMX-a): opis (`name="opis"`, najviše 500 znakova, `hx-post`, `hx-target="closest li"`, `hx-swap="outerHTML"`), „Gore”/„Dolje” (`name="smjer"` `gore`/`dolje`, `hx-target="#mediji"`), „Postavi kao profilnu” (samo gotova, neskrivena slika koja još nije profilna), link „Obriši” na potvrdu. |
| `vlasnik/medij_brisanje.html` | `mediji.vlasnik.obrisi` | `/vlasnik/<KOD>/mediji/<id>/obrisi/` | `grob`, `kod`, `medij` | Potvrda brisanja: POST forma na istu adresu s `{% csrf_token %}`. Brisanje briše i datoteke u pohrani. |
| `emailovi/prijava.txt` | `vlasnik.prijava.zatrazi_link_za_prijavu` | e-mail | `link` (str), `minuta` (int) | Obični tekst (bez HTML-a), unutar `{% autoescape off %}`, da se link ne pokvari. |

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

## Mediji (P-28 do P-31)

Statusi medija (`medij.status`): `ceka_upload` (stvoren, datoteka se šalje),
`u_obradi` (stigla, čeka radni proces), `gotov`, `greska` (u `poruka_greske` je
poruka za korisnika na hrvatskom). `medij.skriven` postavlja samo administrator.
Posjetitelj vidi isključivo `gotov` i `skriven=False`, i to filtrira pogled.

Svi linkovi na datoteke (`.url`) su potpisani i vrijede sat vremena. Ne spremaj ih
u predmemoriju i ne prepisuj ih ručno. Lokalno (bez R2) vode na `/mediji/datoteka/…`.

Poruke koje upload može prikazati (iz poslužitelja): nepodržana vrsta, slika veća
od 30 MB, video veći od 1 GB, 300 slika po grobu, 20 minuta videa po grobu,
nema dovoljno mjesta, datoteka nije stigla, datoteka ne odgovara prijavljenoj.
Obrada može javiti: video dulji od 5 minuta, datoteka nije slika ili video, obrada nije uspjela.

Dok ima medija u obradi, popis se osvježava svakih 5 sekundi i pritom zamjenjuje
cijeli popis, pa i polje opisa u koje vlasnik možda upravo piše.
