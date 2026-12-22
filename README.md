# Vječna spomen

[![testovi](https://github.com/PeroPeki/groblje_projekt/actions/workflows/testovi.yml/badge.svg)](https://github.com/PeroPeki/groblje_projekt/actions/workflows/testovi.yml)

Digitalna spomen-stranica uz QR pločicu na grobu: posjetitelj skenira kod, upiše lozinku groba i otvara profil pokojnika sa slikama, videom, obitelji i knjigom sjećanja.

> **Stanje projekta:** MVP za portfolio, s izmišljenim podacima. Aplikacija radi lokalno od
> početka do kraja, a testovi prolaze. Javni demo, snimke zaslona, pravi dizajn (predlošci
> su zasad privremeni) i provjera na stvarnim mobitelima još nisu gotovi.

## Sadržaj

1. [Što radi](#što-radi)
2. [Arhitektura](#arhitektura)
3. [Sigurnost i privatnost](#sigurnost-i-privatnost)
4. [Tehnologije](#tehnologije)
5. [Pokretanje lokalno](#pokretanje-lokalno)
6. [Testovi](#testovi)
7. [Produkcija i Docker](#produkcija-i-docker)
8. [Struktura projekta](#struktura-projekta)
9. [Dokumentacija](#dokumentacija)
10. [Tim](#tim)

## Što radi

Jedna web aplikacija, prilagođena prvenstveno mobitelu, s četiri vrste korisnika:

- **Posjetitelj** skenira QR kod na grobu (`/g/K7M4QX`). Vidi zaključani ekran s nazivom
  groba i groblja, upiše lozinku groba i otvara popis pokojnika ili, ako je pokojnik jedan,
  odmah njegov profil: profilna slika, biografija, odjeljak „Obitelj”, galerija, video i
  knjiga sjećanja.
  Uređaj se pamti 12 mjeseci. Rodbina na daljinu ulazi obiteljskim linkom, bez lozinke.
  Tko nema lozinku, šalje vlasniku zahtjev za pristup. Na svakom sadržaju je gumb „Prijavi”.
- **Obitelj (vlasnik)** dobiva pločicu i aktivacijski kod na papiru. Čarobnjakom u četiri
  koraka aktivira pločicu (aktivacijski kod → grob i lozinka → prvi pokojnik → slike), a
  zatim se prijavljuje linkom poslanim e-mailom, bez lozinke. U vlasničkom dijelu uređuje
  pokojnike i srodnike, šalje slike i videe s mobitela (obrađuju se automatski), odobrava
  poruke u knjizi sjećanja, odgovara na zahtjeve za pristup, mijenja lozinku groba,
  odjavljuje zapamćene uređaje i poništava obiteljski link. Vlasnički dio se može dodati na
  početni zaslon mobitela (PWA).
- **Partner (uprava groblja)** prodaje pločice. Na `/partner/` vidi koliko je pločica na
  zalihi i aktivirano te mjesečni izvještaj s CSV-om, bez profila i imena pokojnika.
- **Administrator** u Django adminu stvara partnere i serije pločica (ZIP s QR slikama i
  aktivacijskim kodovima), traži grobove, rješava prijave sadržaja (rok 7 dana), gleda
  mjesečni obračun po partneru, izvozi grob u ZIP i, kao usluga obitelji, ulazi u
  vlasnički dio groba (svaki takav ulaz se bilježi).

Plaćanja u aplikaciji nema: obitelj plaća upravi groblja na šalteru, a aplikacija bilježi
aktivacije iz kojih nastaje obračun. Sve odluke o proizvodu su u [`docs/odluke.md`](docs/odluke.md).

## Arhitektura

Jedna Django aplikacija (monolit) s pozadinskim radnim procesom za obradu medija. Mediji
ne prolaze kroz poslužitelj: preglednik ih šalje izravno u Cloudflare R2 i odande ih
dohvaća, oboje preko privremenih potpisanih linkova.

```mermaid
flowchart LR
  P["Preglednik<br/>(mobitel)"]
  subgraph H["Hosting (Docker slika)"]
    W["Django + gunicorn<br/>(web)"]
    Q["django-q2 qcluster<br/>(radni proces)"]
    F["ffmpeg, Pillow"]
  end
  DB[("PostgreSQL<br/>podaci i red zadataka")]
  R2[("Cloudflare R2<br/>privatni spremnik")]
  M["E-mail servis<br/>(SMTP)"]

  P -- "HTTPS: stranice, forme, HTMX" --> W
  P -- "PUT / GET potpisanim linkom" --> R2
  W --> DB
  Q --> DB
  W -- "zadatak u red" --> DB
  Q --> F
  Q -- "izvornik ⇄ obrađeno" --> R2
  W -- "linkovi za prijavu, obavijesti" --> M
```

- Lokalno sve radi bez vanjskih servisa: umjesto R2 mapa `media/` s lokalnim potpisanim
  linkovima, umjesto SMTP-a ispis e-mailova u terminal, a umjesto PostgreSQL-a može i SQLite.
- Model podataka (grob, pločica, pokojnik, srodnik, medij...) s dijagramom: [`docs/modeli.md`](docs/modeli.md).
- Dijelovi aplikacije, glavni tokovi, pozadinski zadaci, pohrana i produkcija: [`docs/arhitektura.md`](docs/arhitektura.md).

## Sigurnost i privatnost

- **Sve je zadano privatno.** Zaključani ekran prikazuje samo naziv groba i partnera, a
  pristup se provjerava prije dohvaćanja sadržaja. Nepostojeća i neaktivirana pločica daju
  isti odgovor.
- **Tajne samo kao hash.** Lozinke grobova i aktivacijski kodovi spremaju se kao hash, a
  tokeni nastaju kroz `secrets`.
- **Ograničenje pokušaja:** lozinka groba, aktivacijski kod, link za prijavu, prijava u
  administraciju, zahtjevi, poruke i prijave imaju granice po IP adresi i po cilju.
- **Potpisani kolačić pristupa** (12 mjeseci) s verzijom: vlasnik jednim klikom odjavljuje
  sve zapamćene uređaje, a poništeni obiteljski link odmah gubi pristup.
- **Mediji samo preko potpisanih linkova** koji vrijede sat vremena; spremnik nije javan.
  Slikama se uklanjaju EXIF i GPS, a ffmpeg radi s argumentima kao listom i uz vremensko ograničenje.
- **Vlasnički dio:** tuđi grob je 404, a objekti se uvijek traže kroz grob. Test obilazi sve
  vlasničke adrese kao drugi korisnik.
- **Bez indeksiranja** (`X-Robots-Tag`, `robots.txt`), sigurnosna zaglavlja, HTTPS i HSTS u
  produkciji, logovi bez tokena iz adresa.
- **Privatnost obitelji:** živuća osoba prikazuje se samo imenom i srodstvom, uz pristanak.
  Oznaka grobnog mjesta nije vidljiva posjetiteljima, a partner ne vidi profile ni e-mailove.

Gdje je koje pravilo provedeno u kodu: [`docs/arhitektura.md`](docs/arhitektura.md#sigurnosna-pravila-i-gdje-su-u-kodu).
Nalazi sigurnosnog pregleda MVP-a, popravci i otvorena pitanja: [`docs/sigurnosni_pregled.md`](docs/sigurnosni_pregled.md).

## Tehnologije

Python 3.13 / 3.14, Django 6.1, PostgreSQL 18 (radi i na SQLite-u), HTMX 2, Tailwind CSS 4
preko `django-tailwind-cli` (bez Node.js-a i CDN-a), `django-sesame` (prijava linkom),
`django-q2` (pozadinski zadaci, red čekanja u bazi, bez Redisa), `django-storages` + `boto3`
(Cloudflare R2), Pillow i pillow-heif (slike), ffmpeg (video), `segno` (QR), WhiteNoise i
gunicorn (produkcija), Docker. Točne verzije su u `requirements.txt`.

## Pokretanje lokalno

Upute vrijede za macOS; za Windows su navedene razlike. Naredbe se pokreću u mapi projekta.

### 1. Preduvjeti

- **Git**
- **Python 3.13 ili 3.14**
- **ffmpeg** (obrada videa, demo podaci i testovi): macOS `brew install ffmpeg`, Windows
  `winget install Gyan.FFmpeg`. Ako nije u PATH-u, putanje se upisuju u `.env` kao `FFMPEG` i `FFPROBE`.
- **PostgreSQL 18** samo ako želiš bazu kao u produkciji; za početak je dovoljan SQLite.

Node.js nije potreban.

### 2. Preuzimanje i virtualno okruženje

macOS:
```
git clone https://github.com/PeroPeki/groblje_projekt.git
cd groblje_projekt
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):
```
git clone https://github.com/PeroPeki/groblje_projekt.git
cd groblje_projekt
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Ako PowerShell javi da ne smije pokretati skripte, jednom pokreni
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` pa ponovno aktiviraj.

Svaki put kad otvoriš novi terminal, prvo aktiviraj okruženje (`source .venv/bin/activate`
ili `.venv\Scripts\activate`). Ispred prompta tada piše `(.venv)`.

### 3. Datoteka `.env`

Kopiraj primjer (macOS: `cp .env.example .env`, Windows: `copy .env.example .env`) i u `.env` upiši:

- `SECRET_KEY`: dugi slučajni niz, dobiješ ga naredbom
  `python -c "import secrets; print(secrets.token_urlsafe(50))"`;
- `DATABASE_URL`: vidi sljedeći korak.

Ostale varijable su opisane u `.env.example` i za lokalni rad mogu ostati kakve jesu.
`.env` se **nikad** ne šalje u Git.

### 4. Baza podataka

**Najjednostavnije: SQLite**, ne treba ništa instalirati. U `.env`:
```
DATABASE_URL=sqlite:///db.sqlite3
```

**PostgreSQL (kao u produkciji)**, na macOS-u:
```
brew install postgresql@18
brew services start postgresql@18
createuser vjecnaspomen --pwprompt
createdb vjecnaspomen --owner vjecnaspomen
```
i u `.env`: `DATABASE_URL=postgres://vjecnaspomen:<lozinka>@localhost:5432/vjecnaspomen`.
Korisnik baze treba i pravo stvaranja baza (`ALTER USER vjecnaspomen CREATEDB;` u `psql`),
jer testovi stvaraju privremenu bazu.

### 5. Migracije i administrator

```
python manage.py migrate
python manage.py createsuperuser
```

Migracije stvaraju i dnevni raspored pozadinskih zadataka (vidi [korak 9](#9-slike-i-video-lokalno)).

### 6. Pokretanje: tri terminala

U svakom terminalu prvo aktiviraj okruženje.

```
python manage.py tailwind watch     # 1. CSS: Tailwind prati predloške
python manage.py runserver          # 2. stranica na http://localhost:8000/
python manage.py qcluster           # 3. obrada slika i videa, izvozi i dnevni raspored
```

Prvi put Tailwind preuzima svoj program (~80 MB), pa treba pričekati. Kad promijeniš klasu
u predlošku, CSS se sam ponovno generira: samo osvježi stranicu. Ako ne radiš s medijima,
dovoljna je i jedna naredba za CSS i stranicu zajedno: `python manage.py tailwind runserver`.

Nakon toga otvori:

- http://localhost:8000/: probna stranica (velik naslov znači da Tailwind radi, a gumb
  „Isprobaj HTMX” provjerava HTMX);
- http://localhost:8000/admin/: administracija (račun iz `createsuperuser`);
- http://localhost:8000/vlasnik/prijava/: prijava vlasnika i partnera linkom na e-mail.

### 7. Demo podaci

```
python manage.py napuni_demo
```

Stvara potpuno izmišljen demo: partnera „Gradsko groblje Primjerovo (demo)”, seriju
`DEMO-01` od 10 pločica (5 aktiviranih, 5 za isprobavanje čarobnjaka), grob
„Obitelj Kovačić” s tri pokojnika, slikama, videom, srodnicima i porukama, grob s
jednim pokojnikom te korisnike vlasnika i partnera na `@example.com`. Sadržaj je u
`demo/sadrzaj.json`, a slike i video napravila je skripta `demo/napravi_datoteke.py`
(izvori i licence: `demo/IZVORI.md`). Mediji prolaze istu obradu kao upload, pa
treba ffmpeg; `qcluster` nije potreban.

Naredba na kraju ispisuje tablicu s kodovima, linkovima, lozinkom grobova i
aktivacijskim kodovima i sprema je u `demo/demo_pristup.csv` (nije u Gitu). Lozinka
je svaki put nova, osim ako je zadaš: `--lozinka <lozinka>`. Ponovno pokretanje briše
samo stari demo i stvara ga iznova, s istim kodovima pločica. Uz `DEBUG=False`
naredba odbija rad, osim sa zastavicom `--da-sigurno` (javni demo poslužitelj).
Vlasnik i partner prijavljuju se na `/vlasnik/prijava/` svojom demo adresom; link
se lokalno ispisuje u terminal.

**Javni demo bez e-maila (`DEMO_ULAZ`).** Uz `DEMO_ULAZ=True` u `.env` postoji stranica
`/demo/`: link na demo grob s lozinkom, neaktivirana demo pločica s aktivacijskim kodom i
gumbi „Uđi kao demo vlasnik” i „Uđi kao demo partner”. Lozinka i kodovi tada nisu
slučajni, nego izvedeni iz `SECRET_KEY`, pa ih stranica može prikazati, a u bazi su i dalje
samo hashevi. U demo grobovima nisu mogući upload, slanje e-mailova, brisanje ni promjena
postavki groba, a demo se svako jutro u 4 sata vraća na početno stanje (treba `qcluster`).
Nakon uključivanja jednom pokreni `napuni_demo` (bez `--lozinka`), da lozinka i kodovi budu
izvedeni. Zadano je `DEMO_ULAZ=False` i tada `/demo/` ne postoji.

**Probni grobovi za rad na predlošcima:** `python manage.py napravi_probni_grob` stvara
dva mala izmišljena groba (jedan s dva pokojnika, jedan s jednim) i ispisuje njihove
adrese i lozinku. Radi samo uz `DEBUG=True`, ponovno pokretanje ne stvara duplikate, a
`--ponovno` ih vraća na početno stanje. Stanja koja se na njima mogu vidjeti popisana su
u [`docs/predlosci.md`](docs/predlosci.md).

### 8. E-mail u razvoju

Lokalno se e-mailovi ne šalju, nego se ispisuju u terminal. Link za prijavu
(`/vlasnik/prijava/`) šalje pozadinski proces, pa se ispisuje u terminalu u kojem radi
`qcluster` (bez njega link ne stiže); ostali e-mailovi ispisuju se u terminalu
`runserver`-a. Nakon aktivacije obitelj nije automatski prijavljena: na završnom ekranu
traži link za prijavu, kao i inače (tako se ne otkriva postoji li račun s tom adresom). Za stvarno slanje
upisuju se `EMAIL_*` varijable iz `.env.example`. Prijave sadržaja (gumb „Prijavi”)
stižu na adresu iz `PRIJAVE_EMAIL`; bez nje su samo u adminu (*Prijave sadržaja*).

### 9. Slike i video lokalno

Bez Cloudflare R2 (`R2_BUCKET` prazan u `.env`) slike i videi spremaju se u mapu
`media/`, a upload i prikaz rade preko lokalnih potpisanih linkova, samo uz
`DEBUG=True`. Mediji su uvijek privatni: kako to radi i kako se spaja R2 opisano
je u [`docs/arhitektura.md`](docs/arhitektura.md#pohrana-lokalno-i-cloudflare-r2).

Slike i videe obrađuje pozadinski radni proces (`qcluster` iz koraka 6). Bez njega
mediji ostaju „u obradi”. Uspješni i neuspjeli zadaci te dnevni raspored (čišćenje
starih pokušaja, nedovršenih uploada i starih izvoza) vide se u adminu pod *Django Q*.

### 10. Proba na mobitelu (ista Wi-Fi mreža)

1. Saznaj IP adresu računala: macOS `ipconfig getifaddr en0`, Windows `ipconfig` (redak *IPv4 Address*).
2. Dodaj je u `.env`: `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.23` (s tvojom adresom), a
   da QR kodovi novih serija vode na računalo, i `QR_BAZNI_URL=HTTP://192.168.1.23:8000/G/`.
3. Pokreni `python manage.py runserver 0.0.0.0:8000` (uz `tailwind watch` i `qcluster`).
4. Na mobitelu otvori `http://192.168.1.23:8000`.

Na Windowsu vatrozid može pitati za dopuštenje: dopusti pristup za privatne mreže.

**Početni zaslon (PWA):** vlasnički dio ima manifest (`static/manifest.webmanifest`),
pa ga vlasnik može dodati na početni zaslon. Chrome na Androidu nudi „Instaliraj
aplikaciju” samo preko HTTPS-a, pa se to preko `http://192.168.…` ne može isprobati
(na iPhoneu „Dodaj na početni zaslon” radi i tada). Ikone u `static/img/ikone/` su
privremene; ponovno se stvaraju naredbom `python alati/napravi_ikone.py`.

### 11. Administracija i izvoz groba

**Serija pločica:** Admin → *Serije pločica* → *Dodaj* (partner, oznaka, broj komada,
cijena). Odmah se preuzima ZIP s QR slikama (SVG i PNG) i `kodovi.csv` s aktivacijskim
kodovima, koji je **jedina kopija** tih kodova. Detalji: [`docs/modeli.md`](docs/modeli.md#qr-kodovi-p-10).

U adminu se grob traži po kodu, nazivu, vlasniku, e-mailu kontakta ili oznaci grobnog
mjesta. Superuser uz svaki grob ima link „Otvori vlasnički dio” (usluga postavljanja
sadržaja); svaki takav ulaz u tuđi grob bilježi se u log `vlasnik.dozvole`. Mjesečni
izvještaj po partneru je pod *Partneri: izvještaji → Mjesečni izvještaj*. Korisnika partnera
stvaraš pod *Korisnici* (e-mail i partner); on se prijavljuje istim linkom na
`/vlasnik/prijava/` i dolazi na `/partner/`.

Izvoz groba u ZIP (podaci, obrađeni mediji i `index.html` koji se otvara bez interneta):

```
python manage.py izvezi_grob <KOD>
```

Bez `--izlaz` ZIP se sprema kao `izvoz-<KOD>.zip` u trenutnu mapu. Takvi su ZIP-ovi u
`.gitignore`, jer sadrže privatne podatke, a repozitorij je javan. Drugo ime ili mapu zadaješ
s `--izlaz <putanja>.zip`; tada pazi da ZIP ne završi u Gitu.

Isto radi akcija „Izvezi u ZIP” na popisu grobova: ZIP nastaje u pozadinskom zadatku
(treba `qcluster`), a link za preuzimanje (vrijedi 24 sata) je pod *Izvozi grobova*.
Izvozi stariji od 7 dana brišu se sami. Detalji su u [`docs/modeli.md`](docs/modeli.md#izvoz-groba-u-zip-p-36).

### Česti problemi

- **`ModuleNotFoundError: No module named 'django'`**: okruženje nije aktivirano.
- **`ImproperlyConfigured: Set the SECRET_KEY environment variable`** (ili `DATABASE_URL`,
  `ALLOWED_HOSTS`): nema datoteke `.env` ili u njoj nedostaje ta varijabla.
- **Stranica je bez stila:** ne radi `tailwind watch` (ili `tailwind runserver`), pa
  `static/css/izlaz.css` još ne postoji.
- **Klasa se ne primjenjuje:** Tailwind ne prepoznaje klase sastavljene od dijelova
  (`text-{{ velicina }}`), klasa mora biti napisana cijela. Pomoć: `python manage.py tailwind troubleshoot`.
- **`DisallowedHost`**: adresa s koje otvaraš stranicu nije u `ALLOWED_HOSTS` u `.env`.
- **Slika ili video stalno „u obradi”:** ne radi `qcluster`. Za video provjeri i
  `ffmpeg -version`; greške zadataka su u adminu pod *Django Q → Failed tasks*.
- **Upload ili prikaz medija vraća 404 uz `DEBUG=False`:** lokalna pohrana radi samo uz
  `DEBUG=True`; bez toga treba R2 (provjera `mediji.W001`).
- **Prijava u `/admin/` javlja „Previše pokušaja”:** nakon 5 pogrešnih lozinki s iste
  adrese prijava je zaključana 15 minuta. Lokalno blokadu odmah ukidaš brisanjem zapisa:
  `python manage.py shell -c "from pristup.models import NeuspjeliPokusaj; NeuspjeliPokusaj.objects.filter(vrsta='admin').delete()"`.
- **Testovi padaju s `permission denied to create database`:** korisniku PostgreSQL-a
  nedostaje pravo `CREATEDB` (korak 4).

## Testovi

```
python manage.py test
```

Testovi sami stvaraju privremenu bazu i svoje podatke, pa ne diraju tvoju. Ne šalju
stvarne e-mailove i ne zovu vanjske servise (R2 se u testovima nikad ne koristi). Za
testove obrade videa treba ffmpeg.

Iste testove na SQLite-u, bez obzira na `.env`, pokrećeš ovako (macOS):
```
DATABASE_URL=sqlite:///test.sqlite3 python manage.py test
```

Prije svakog commita vrijede i ove dvije provjere:
```
python manage.py check
python manage.py makemigrations --check --dry-run
```

Na GitHubu sve to pri svakom pull requestu i spajanju u `main` pokreće GitHub Actions
(`.github/workflows/testovi.yml`), na PostgreSQL-u 18 i na SQLite-u, uz `DEBUG=False`.
Lokalno se razvija na Pythonu 3.14, a GitHub Actions i Docker slika koriste 3.13. Zato u
kodu ne koristimo mogućnosti koje postoje tek u 3.14.

## Produkcija i Docker

Na hostingu (planiran je Render) aplikacija radi iz Docker slike (`Dockerfile`):
Python 3.13, ffmpeg, Tailwind CSS i statičke datoteke nastaju pri gradnji, a
poslužuje ih WhiteNoise. Pri pokretanju `pokreni.sh` izvrši migracije, u pozadini
pokrene radni proces (`qcluster`) i zatim gunicorn na portu iz `$PORT`. Aplikacija u
slici ne radi kao root. Javni demo još nije objavljen.

**Lokalna proba** treba Docker Desktop i PostgreSQL na računalu:

```
docker build -t vjecnaspomen .
docker run --rm vjecnaspomen ls -a /app          # u slici nema .env
docker run --rm --env-file docker.env -p 8000:8000 vjecnaspomen
```

`docker.env` je zasebna datoteka (nije u Gitu, ne stavljaj je u mapu projekta) s
varijablama iz `.env.example`. Za lokalnu probu u njoj su `DEBUG=False`,
`DATABASE_URL=postgres://<korisnik>:<lozinka>@host.docker.internal:5432/<baza>`,
`ALLOWED_HOSTS=localhost` i, jer lokalno nema HTTPS-a, `SECURE_SSL_REDIRECT=False`,
`SESSION_COOKIE_SECURE=False`, `CSRF_COOKIE_SECURE=False` i `SECURE_HSTS_SECONDS=0`.
Na hostingu se te četiri ne upisuju: uz `DEBUG=False` zadano su uključene. Bez `R2_*`
varijabli upload i prikaz medija u slici ne rade (lokalna pohrana radi samo uz `DEBUG=True`).

I bez Dockera, `runserver` uz `DEBUG=False` traži da se prije pokrene
`python manage.py tailwind build` i `python manage.py collectstatic`.

**Varijable na hostingu:** `SECRET_KEY` (novi), `DEBUG=False`, `ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS` (s `https://`), `DATABASE_URL`, `IZA_PROXYJA=True`,
`QR_BAZNI_URL`, `EMAIL_*` i `DEFAULT_FROM_EMAIL`, `PRIJAVE_EMAIL` te `R2_*`.
Uz `R2_BUCKET` obavezno upiši i `R2_ENDPOINT`: Content-Security-Policy (`config/csp.py`)
iz njega dopušta slike, video i upload. Doda li se kasnije CDN ili vlastita domena za
medije, treba je dodati u `config/csp.py`.
Za javni demo i `DEMO_ULAZ=True`: u Renderu *Environment* dodaj varijablu, spremi (servis
se ponovno pokrene), pa u *Shell* jednom pokreni `python manage.py napuni_demo --da-sigurno`.
Od tada demo vraća dnevni raspored, a `/demo/` je ulaz za posjetitelje.
`IZA_PROXYJA=True` uključuje i `SECURE_PROXY_SSL_HEADER`, jer proxy hostinga
javlja da je zahtjev stigao preko HTTPS-a, a IP adresa posjetitelja (za ograničenje
pokušaja) čita se iz `X-Forwarded-For`.

**Provjera postavki:** `python manage.py check --deploy` s produkcijskim varijablama.
Svjesno prihvaćena upozorenja:

- `mediji.W001` dok R2 nije postavljen (bez R2 upload i prikaz medija ne rade uz `DEBUG=False`);
- `security.W021` (HSTS preload): preload ima smisla tek s vlastitom domenom i
  HSTS-om od godinu dana, a počinjemo s `SECURE_HSTS_SECONDS=3600`.

Bez `EMAIL_HOST` provjera javlja grešku `mail.E001`, jer bi se e-mailovi samo ispisivali.

**Svjesni kompromis: radni proces u istom servisu kao web.** Za demo `qcluster`
radi u istom kontejneru kao gunicorn, što štedi trošak drugog servisa. Posljedice:
obrada videa (ffmpeg) troši memoriju i procesor istog servisa, pa web za to vrijeme
može biti sporiji; ako se `qcluster` sruši, `pokreni.sh` ga ponovno pokreće, ali
hosting to ne vidi. Za pravi rad (pilot) radni proces ide u zaseban servis (*Background
Worker*) iz iste slike, s naredbom `python manage.py qcluster`.

**Logovi bez tajni.** Obiteljski link ima token u adresi (`/g/<KOD>/o/<token>/`), a
link za prijavu u upitu (`?sesame=…`). gunicorn zato zapisuje samo vrijeme, metodu,
skraćenu putanju (`/g/K7M4QX/o/***/`), status, veličinu i trajanje, bez IP adrese,
upita, Referera i kolačića (`gunicorn.conf.py`, `config/dnevnik.py`). Isto vrijedi
za zapise grešaka 500. Logovi samog hostinga (proxyja) su izvan aplikacije.

## Struktura projekta

| Mapa | Što je unutra |
|---|---|
| `config/` | postavke (`settings.py`), glavni URL-ovi (`urls.py`) i logovi bez tokena (`dnevnik.py`) |
| `korisnici/` | vlastiti model korisnika `Korisnik` (jedinstveni e-mail, veza na partnera) |
| `jezgra/` | glavni modeli (partner, serija, pločica, grob, pokojnik, srodnik), admin, kodovi i QR, izvoz u ZIP, demo podaci, probna početna stranica |
| `pristup/` | javni dio: `/g/<KOD>/`, zaključani ekran, lozinka groba, pamćenje uređaja, ograničenje pokušaja, obiteljski link, zahtjev za pristup |
| `aktivacija/` | čarobnjak za aktivaciju pločice: aktivacijski kod → grob i lozinka → prvi pokojnik → slike |
| `vlasnik/` | vlasnički dio: prijava linkom na e-mail, popis grobova, postavke, pokojnici i srodnici, zahtjevi za pristup |
| `mediji/` | slike i video: pohrana (lokalno ili R2), upload, kvote, obrada, prikaz potpisanim linkovima |
| `knjiga/` | knjiga sjećanja s odobravanjem i gumb „Prijavi” (prijave sadržaja u adminu) |
| `partneri/` | mjesečni izvještaj o aktivacijama (admin) i pregled za partnera (`/partner/`) |
| `templates/` | svi HTML predlošci (`base.html` je okvir za sve stranice) |
| `static/` | JavaScript, HTMX, ikone i manifest; `css/izlaz.css` generira Tailwind i nije u Gitu |
| `tailwind/ulaz.css` | izvorni Tailwind CSS i tema (boje, fontovi) |
| `demo/` | izmišljeni demo sadržaj, skripta za demo slike i video, izvori i licence |
| `alati/` | pomoćne skripte (privremene ikone za početni zaslon) |
| `docs/` | odluke, arhitektura, modeli, predlošci i planovi rada |

## Dokumentacija

| Dokument | Sadržaj |
|---|---|
| [`docs/odluke.md`](docs/odluke.md) | odluke o proizvodu, poslovnom modelu i tehnologiji, rječnik pojmova |
| [`docs/arhitektura.md`](docs/arhitektura.md) | dijelovi aplikacije, tokovi, sigurnost, pozadinski zadaci, pohrana, produkcija |
| [`docs/modeli.md`](docs/modeli.md) | dijagram modela i pravila koja iz njih slijede |
| [`docs/sigurnosni_pregled.md`](docs/sigurnosni_pregled.md) | sigurnosni pregled MVP-a: nalazi, popravci i prijedlozi za odluke |
| [`docs/predlosci.md`](docs/predlosci.md) | ugovor između pogleda i predložaka (varijable, forme, HTMX) |
| [`docs/plan/`](docs/plan/) | planovi rada po koracima (razvoj i dizajn) |

## Tim

- **Petar Car**: arhitektura i razvoj.
- **Karlo Vlašić**: dizajn i testiranje na mobitelima (u tijeku).

---

© 2026 Petar Car i Karlo Vlašić. Sva prava pridržana. Kod je javno vidljiv radi portfolija, ali se ne smije koristiti, kopirati ni mijenjati bez pisanog dopuštenja.
