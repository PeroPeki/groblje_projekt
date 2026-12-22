# Vječna spomen

[![testovi](https://github.com/PeroPeki/groblje_projekt/actions/workflows/testovi.yml/badge.svg)](https://github.com/PeroPeki/groblje_projekt/actions/workflows/testovi.yml)

Digitalna spomen-stranica uz QR pločicu na grobu: posjetitelj skenira kod i otvara profil pokojnika sa slikama, videom i knjigom sjećanja.

Tehnologije: Django 6.1, PostgreSQL 18, Tailwind CSS 4 (bez Node.js), HTMX 2.

## Pokretanje

Potrebni su **Git** i **Python 3.13 ili 3.14**. Node.js nije potreban.

### 1. Preuzimanje i virtualno okruženje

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

Svaki put kad otvoriš novi terminal, prvo aktiviraj okruženje (`source .venv/bin/activate` ili `.venv\Scripts\activate`). Ispred prompta tada piše `(.venv)`.

### 2. Datoteka `.env`

Kopiraj primjer (macOS: `cp .env.example .env`, Windows: `copy .env.example .env`) i u `.env` upiši:

- `SECRET_KEY`: dugi slučajni niz, dobiješ ga naredbom `python -c "import secrets; print(secrets.token_urlsafe(50))"`;
- `DATABASE_URL`: vidi sljedeći korak.

`.env` se **nikad** ne šalje u Git.

### 3. Baza podataka

**Najjednostavnije (rad na predlošcima i dizajnu):** SQLite, ne treba ništa instalirati. U `.env`:
```
DATABASE_URL=sqlite:///db.sqlite3
```

**PostgreSQL (kao u produkciji):** na macOS-u
```
brew install postgresql@18
brew services start postgresql@18
createuser vjecnaspomen --pwprompt
createdb vjecnaspomen --owner vjecnaspomen
```
i u `.env`: `DATABASE_URL=postgres://vjecnaspomen:<lozinka>@localhost:5432/vjecnaspomen`.

Zatim:
```
python manage.py migrate
python manage.py createsuperuser
```

### 4. Pokretanje

```
python manage.py tailwind runserver
```

Prvi put se preuzima Tailwind program (~80 MB), pa treba pričekati. Nakon toga otvori:

- http://localhost:8000/: probna stranica (velik naslov znači da Tailwind radi, a gumb „Isprobaj HTMX” provjerava HTMX)
- http://localhost:8000/admin/: administracija (prijava računom iz `createsuperuser`)

Tailwind prati predloške i sam ponovno generira CSS kad promijeniš klasu: samo osvježi stranicu.

### E-mail u razvoju

Lokalno se e-mailovi ne šalju, nego se ispisuju u terminal u kojem radi `runserver`.
Link za prijavu (`/vlasnik/prijava/`) zato kopiraš iz terminala. Za stvarno slanje
upisuju se `EMAIL_*` varijable iz `.env.example`.
Prijave sadržaja (gumb „Prijavi”) stižu na adresu iz `PRIJAVE_EMAIL`; bez nje su
samo u adminu (*Prijave sadržaja*).

### 5. Probni grob

```
python manage.py napravi_probni_grob
```

Stvara dva izmišljena groba s lozinkom `demo123` i ispisuje njihove adrese
(`/g/PRB234/` s dva pokojnika i `/g/PRB345/` s jednim). Naredba radi samo uz
`DEBUG=True`, a ponovno pokretanje ne stvara duplikate. Popis stanja koja se na
njima mogu vidjeti je u `docs/predlosci.md`.

### 6. Proba na mobitelu (ista Wi-Fi mreža)

1. Saznaj IP adresu računala: macOS `ipconfig getifaddr en0`, Windows `ipconfig` (redak *IPv4 Address*).
2. Dodaj je u `.env`: `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.23` (s tvojom adresom).
3. Pokreni `python manage.py tailwind runserver 0.0.0.0:8000`.
4. Na mobitelu otvori `http://192.168.1.23:8000`.

Na Windowsu vatrozid može pitati za dopuštenje: dopusti pristup za privatne mreže.

### 7. Slike i video lokalno

Bez Cloudflare R2 (`R2_BUCKET` prazan u `.env`) slike i videi spremaju se u mapu
`media/`, a upload i prikaz rade preko lokalnih potpisanih linkova, samo uz
`DEBUG=True`. Mediji su uvijek privatni: kako to radi i kako se spaja R2 opisano
je u `docs/arhitektura.md`.

Slike i videe obrađuje pozadinski radni proces (`django-q2`, red čekanja je u
bazi, Redis nije potreban). Za rad s medijima zato trebaju **tri terminala**:

```
python manage.py tailwind watch     # 1. CSS
python manage.py runserver          # 2. stranica
python manage.py qcluster           # 3. obrada slika i videa
```

Bez `qcluster` mediji ostaju „u obradi”. Uspješni i neuspjeli zadaci te dnevni
raspored (čišćenje starih pokušaja i nedovršenih uploada) vide se u adminu pod
*Django Q*. Obrada videa traži ffmpeg (`brew install ffmpeg`); ako nije u PATH-u,
putanje se upisuju u `.env` kao `FFMPEG` i `FFPROBE`.

### 8. Administracija i izvoz groba

U adminu se grob traži po kodu, nazivu, vlasniku, e-mailu kontakta ili oznaci grobnog
mjesta. Superuser uz svaki grob ima link „Otvori vlasnički dio” (usluga postavljanja
sadržaja); svaki takav ulaz u tuđi grob bilježi se u log `vlasnik.dozvole`.

Izvoz groba u ZIP (podaci, obrađeni mediji i `index.html` koji se otvara bez interneta):

```
python manage.py izvezi_grob PRB234 --izlaz izvoz-PRB234.zip
```

Isto radi akcija „Izvezi u ZIP” na popisu grobova: ZIP nastaje u pozadinskom zadatku
(treba `qcluster`), a link za preuzimanje (vrijedi 24 sata) je pod *Izvozi grobova*.
Izvozi stariji od 7 dana brišu se sami. Detalji su u `docs/modeli.md`.

### Česti problemi

- **`ModuleNotFoundError: No module named 'django'`**: okruženje nije aktivirano.
- **Klasa se ne primjenjuje:** Tailwind ne prepoznaje klase sastavljene od dijelova (`text-{{ velicina }}`), klasa mora biti napisana cijela. Pomoć: `python manage.py tailwind troubleshoot`.
- **`DisallowedHost`**: adresa s koje otvaraš stranicu nije u `ALLOWED_HOSTS` u `.env`.

## Testovi

```
python manage.py test
```

Testovi sami stvaraju privremenu bazu i svoje podatke, pa ne diraju tvoju. Na GitHubu
ih pri svakom pull requestu pokreće GitHub Actions (`.github/workflows/testovi.yml`),
na PostgreSQL-u 18 i na SQLite-u.

Lokalno se razvija na Pythonu 3.14, a GitHub Actions koristi 3.13 (ista verzija
planirana je i za poslužitelj). Zato u kodu ne koristimo mogućnosti koje postoje
tek u 3.14.

## Struktura

| Mapa | Što je unutra |
|---|---|
| `config/` | postavke projekta (`settings.py`) i glavni URL-ovi (`urls.py`) |
| `korisnici/` | vlastiti model korisnika `Korisnik` |
| `jezgra/` | glavni modeli (partner, pločica, grob, pokojnik), admin i probna početna stranica |
| `pristup/` | javni dio: `/g/<KOD>/`, zaključani ekran, lozinka groba, pamćenje uređaja, ograničenje pokušaja, obiteljski link, zahtjev za pristup |
| `vlasnik/` | vlasnički dio: prijava linkom na e-mail, popis grobova, postavke, pokojnici i srodnici, zahtjevi za pristup |
| `aktivacija/` | čarobnjak za aktivaciju pločice: aktivacijski kod → grob i lozinka → prvi pokojnik → slike |
| `knjiga/` | knjiga sjećanja s odobravanjem i gumb „Prijavi” (prijave sadržaja u adminu) |
| `partneri/` | mjesečni izvještaj o aktivacijama (admin) i pregled za partnera (`/partner/`) |
| `templates/` | svi HTML predlošci (`base.html` je okvir za sve stranice) |
| `static/` | CSS, JavaScript, slike i fontovi koji se poslužuju pregledniku |
| `tailwind/ulaz.css` | izvorni Tailwind CSS i tema (boje, fontovi) |
| `docs/` | odluke, planovi rada, popis predložaka (`predlosci.md`) |

---

© 2026 Petar Car i Karlo Vlašić. Sva prava pridržana. Kod je javno vidljiv radi portfolija, ali se ne smije koristiti, kopirati ni mijenjati bez pisanog dopuštenja.
