# Arhitektura

Kako je aplikacija „Vječna spomen” građena: dijelovi, glavni tokovi, sigurnosna
pravila, pozadinski zadaci, pohrana medija i produkcija. Pokretanje je opisano u
[`README.md`](../README.md), modeli u [`modeli.md`](modeli.md), a predlošci u
[`predlosci.md`](predlosci.md). Što gradimo i zašto: [`odluke.md`](odluke.md).

Dijagrami su u Mermaidu; GitHub ih sam iscrtava.

## Sadržaj

1. [Pregled](#pregled)
2. [Dijelovi aplikacije](#dijelovi-aplikacije)
3. [Glavni tokovi](#glavni-tokovi)
4. [Model podataka ukratko](#model-podataka-ukratko)
5. [Sigurnosna pravila i gdje su u kodu](#sigurnosna-pravila-i-gdje-su-u-kodu)
6. [Pozadinski zadaci i raspored](#pozadinski-zadaci-i-raspored)
7. [Pohrana: lokalno i Cloudflare R2](#pohrana-lokalno-i-cloudflare-r2)
8. [Produkcija](#produkcija)
9. [Upute za Petra: Cloudflare R2](#upute-za-petra-cloudflare-r2-još-nije-napravljeno)

## Pregled

Jedan Django projekt (monolit) poslužuje sva tri dijela iz odluke 16: **javni** (posjetitelji),
**vlasnički** (obitelj) i **administraciju** (mi i partneri). Stranice se iscrtavaju na
poslužitelju (Django predlošci), a HTMX mijenja dijelove stranice bez osvježavanja. Svaka
forma radi i bez JavaScripta.

```mermaid
flowchart LR
  P["Preglednik<br/>(mobitel)"]
  subgraph H["Hosting: jedna Docker slika"]
    W["gunicorn + Django<br/>(web)"]
    Q["qcluster<br/>(django-q2 radni proces)"]
    F["Pillow, ffmpeg"]
  end
  DB[("PostgreSQL<br/>podaci, sesije,<br/>red zadataka")]
  R2[("Cloudflare R2<br/>privatni spremnik")]
  M["SMTP servis"]

  P -- "HTTPS" --> W
  P -- "PUT izvornika /<br/>GET slike i videa,<br/>potpisanim linkom" --> R2
  W --> DB
  Q --> DB
  Q --> F
  Q -- "izvornik / obrađeno" --> R2
  W -- "e-mailovi" --> M
```

- **Nema zasebnog frontenda ni API-ja.** JSON vraćaju samo dva pogleda uploada (priprema i potvrda slanja).
- **Red čekanja je u bazi** (`django-q2` s `orm: default`), pa ne treba Redis.
- **Mediji ne prolaze kroz web proces.** Preglednik ih šalje izravno u R2 i odande ih
  dohvaća. Web proces samo potpisuje linkove, a teški posao radi `qcluster`.
- **Lokalno nijedan vanjski servis nije potreban:** umjesto R2 lokalna mapa `media/` s
  lokalnim potpisanim linkovima, umjesto SMTP-a ispis u terminal, a umjesto PostgreSQL-a
  može i SQLite.

## Dijelovi aplikacije

| Aplikacija | Odgovornost | Važne datoteke |
|---|---|---|
| `config` | postavke iz `.env`, glavni URL-ovi, stranice grešaka, logovi bez tokena | `settings.py`, `urls.py`, `dnevnik.py` |
| `korisnici` | model `Korisnik`: jedinstveni e-mail, neobavezna veza na partnera | `models.py` |
| `jezgra` | modeli `Partner`, `SerijaPlocica`, `Plocica`, `Grob`, `Pokojnik`, `Srodnik`; admin; kodovi i QR; lozinka groba; izvoz u ZIP; demo podaci; `noindex` i `robots.txt` | `models.py`, `admin.py`, `kodovi.py`, `qr.py`, `lozinke.py`, `izvoz.py`, `demo.py`, `middleware.py` |
| `pristup` | javni dio `/g/<KOD>/`: zaključani ekran, lozinka, kolačić pristupa, ograničenje pokušaja, obiteljski link, zahtjev za pristup, profil i veliki prikaz slike | `views.py`, `kolacici.py`, `ogranicenja.py`, `obiteljski_link.py` |
| `aktivacija` | čarobnjak u četiri koraka; stvaranje groba u jednoj transakciji | `views.py`, `servis.py` |
| `vlasnik` | prijava linkom na e-mail, popis grobova, postavke groba, pokojnici i srodnici, zahtjevi za pristup; dekorator dozvola | `prijava.py`, `dozvole.py`, `views.py`, `pokojnici.py`, `zahtjevi.py` |
| `mediji` | model `Medij`, pohrana (lokalno ili R2), kvote, upload, obrada slika i videa, prikaz potpisanim linkovima, brisanje datoteka | `pohrana.py`, `kvote.py`, `upload.py`, `obrada.py`, `video.py`, `prikaz.py`, `vlasnik.py`, `zadaci.py`, `signali.py` |
| `knjiga` | knjiga sjećanja (poruke uz odobrenje vlasnika) i prijave sadržaja | `views.py`, `vlasnik.py`, `prikaz.py`, `admin.py` |
| `partneri` | mjesečni izvještaj (admin i CSV) i pregled za partnera `/partner/` | `izvjestaji.py`, `admin.py`, `views.py` |
| `demo_ulaz` | javni demo (samo uz `DEMO_ULAZ=True`): stranica `/demo/`, ulaz kao demo vlasnik ili partner bez e-maila, zaštita demo grobova, traka „Ovo je demo”, dnevno vraćanje demoa | `views.py`, `racuni.py`, `middleware.py`, `zadaci.py` |

Adrese:

| Adresa | Tko | Aplikacija |
|---|---|---|
| `/g/<KOD>/...` | posjetitelj | `pristup`, `knjiga` |
| `/aktivacija/<KOD>/...` | obitelj s aktivacijskim kodom | `aktivacija` |
| `/vlasnik/...` | kontakt za prijavu (i superuser) | `vlasnik`, a za medije i knjigu pogledi iz `mediji/vlasnik.py` i `knjiga/vlasnik.py` |
| `/mediji/...` | upload iz čarobnjaka; lokalna pohrana (samo razvoj) | `mediji` |
| `/partner/...` | korisnik povezan s partnerom | `partneri` |
| `/demo/...` | posjetitelj javnog demoa (samo uz `DEMO_ULAZ=True`, inače 404) | `demo_ulaz` |
| `/admin/` | osoblje (prijava s ograničenjem pokušaja, `jezgra.views.prijava_administratora`) | sve aplikacije |
| `/izvozi/<potpis>/` | preuzimanje izvoza (samo razvoj, bez R2) | `jezgra` |

Kanonska adresa groba je `/g/K7M4QX/`. Zapis iz QR koda (`HTTPS://.../G/K7M4QX`) i
mala slova preusmjeravaju se na nju (`pristup/urls.py`, odluka 18).

## Glavni tokovi

### Posjetitelj: QR → zaključani ekran → profil

```mermaid
flowchart TD
  A["Skeniranje QR-a: /G/K7M4QX"] --> B["Preusmjeravanje na /g/K7M4QX/"]
  B --> C{"Pločica postoji<br/>i aktivirana je?"}
  C -- "ne (nepostojeća ili neaktivirana:<br/>isti odgovor)" --> AK["Ekran za aktivacijski kod<br/>(korak 1 čarobnjaka)"]
  C -- da --> D{"Ima pristup?<br/>javni prikaz, vlasnik ili<br/>valjan kolačić pristupa"}
  D -- ne --> Z["Zaključani ekran:<br/>samo naziv groba i partnera"]
  Z -- "točna lozinka" --> K["Potpisani kolačić pristupa<br/>(12 mjeseci)"]
  Z -- "pogrešna lozinka" --> L{"Previše<br/>pokušaja?"}
  L -- ne --> Z
  L -- da --> X["429: Previše pokušaja"]
  Z -- "Zatraži pristup" --> ZP["Zahtjev vlasniku (e-mail)"]
  OL["Obiteljski link<br/>/g/KOD/o/token/"] --> K
  K --> D
  D -- da --> E{"Broj pokojnika"}
  E -- "jedan" --> PR["Profil pokojnika"]
  E -- "više" --> PP["Popis pokojnika"] --> PR
```

- **Zaključani ekran** (`pristup.views.zakljucani_ekran`) dobiva samo naziv groba i naziv
  partnera, ne cijeli objekt groba, pa predložak ne može slučajno prikazati pokojnike.
- **Pristup** (`pristup.kolacici.ima_pristup`) ima tko ispuni barem jedno: grob ima
  uključen javni prikaz; prijavljen je kao kontakt za prijavu tog groba ili kao superuser;
  ima valjan kolačić pristupa. Kolačić je potpisan, `HttpOnly`, `SameSite=Lax`, u
  produkciji `Secure`, i šalje se samo na adrese tog groba. Vrijednost je
  `<id groba>:<verzija_pristupa>:<id obiteljskog linka ili ->`, bez lozinke.
- **Profil** se traži tek nakon provjere pristupa i uvijek kroz grob (`grob.pokojnici`),
  pa zaključani ekran ne otkriva ni koji ID-evi pokojnika postoje. Srodnici i mediji
  filtriraju se u pogledu (`srodnici_za_prikaz`, `mediji.prikaz.za_profil`). Profilna
  slika prikazuje se na profilu i na popisu pokojnika, ali samo kao gotova, neskrivena
  slika baš tog pokojnika.
- **Obiteljski link** (`/g/<KOD>/o/<token>/`): token od 43 znaka iz `secrets`, traži se
  zajedno s grobom iz adrese. Nakon ulaska preusmjerava na `/g/<KOD>/`, pa token ne ostaje
  u adresnoj traci. Grob ima najviše jedan aktivan link; poništavanje odmah stvara novi i
  odjavljuje uređaje koji su ušli starim.
- **Zahtjev za pristup** (OP-1): ime, e-mail i poruka idu vlasniku. Vlasnik u
  `/vlasnik/<KOD>/zahtjevi/` bira „Pošalji obiteljski link” (sustav ga šalje e-mailom)
  ili „Odbij” (bez obavijesti). Polje-mamac i ograničenje broja zahtjeva štite od robota.

### Aktivacija pločice

```mermaid
flowchart TD
  S["Skeniranje neaktivirane pločice"] --> K1["1. Aktivacijski kod<br/>(s papira uz pločicu)"]
  K1 -- "pogrešan, tuđi, već aktivirana<br/>ili nepostojeća: ista poruka" --> K1
  K1 -- "točan" --> K2["2. Naziv groba, oznaka grobnog mjesta,<br/>ime vlasnika, e-mail osobe koja vodi profil,<br/>lozinka groba"]
  K2 --> T["Transakcija: zaključaj pločicu,<br/>stvori grob, kopiraj partnera sa serije,<br/>pločica = aktivirana"]
  T --> R{"Račun s tim<br/>e-mailom?"}
  R -- "ne postoji" --> N["Novi račun bez lozinke"]
  R -- "postoji" --> P["Grob se dodaje računu"]
  R -- "administrator, osoblje,<br/>isključen račun" --> C["Kontakt na čekanju<br/>+ napomena za administratora"]
  N --> D["Nitko se ne prijavljuje;<br/>dobrodošlica na upisanu adresu"]
  P --> D
  C --> D
  D --> K3["3. Prvi pokojnik"]
  K3 --> K4["4. Slike (upload kao u vlasničkom dijelu)"]
  K4 --> G["Gotovo"]
```

- Stanje između koraka je u sesiji i vrijedi 60 minuta (`aktivacija/views.py`).
- Kod pločice se ne otkriva: za nepostojeću pločicu računa se lažni hash, da odgovor traje
  jednako dugo kao za postojeću. Pogrešni pokušaji su ograničeni po IP adresi i po pločici.
- Grob nastaje u jednoj transakciji uz `select_for_update` nad pločicom
  (`aktivacija/servis.py`), pa dva istovremena zahtjeva stvaraju samo jedan grob.
- Korak 2 ne otkriva postoji li račun (sigurnosni pregled, S-6): poruka, ishod i završni
  ekran isti su za novu adresu, postojeći račun i adresu administratora, osoblja ili
  isključenog računa. Nakon aktivacije **nitko se ne prijavljuje automatski**; čarobnjak se
  nastavlja preko oznake u sesiji, a za uređivanje se osoba prijavljuje linkom iz e-maila
  (gumb „Pošalji mi link za prijavu” na završnom ekranu). Zato upisom tuđe adrese nitko ne
  ulazi u tuđi račun, a ni ne odjavljuje njegove prijave.
- Adresa administratora ili isključenog računa ne postaje kontakt: grob dobiva isključeni
  račun `kontakt-na-cekanju@vjecnaspomen.invalid` i bilješku u `napomena`, a u zapis ide
  upozorenje s ID-em groba. Pravi kontakt postavlja administrator (odluka 19).
- Svako slanje koraka 2 broji ograničenje `aktivacija_korak2` (10 s iste IP adrese i 20 za
  istu pločicu u sat).
- Lozinka groba (aktivacija i postavke): uz najmanje 6 znakova odbijaju se česte i očite
  lozinke te naziv groba, riječi iz naziva i kod pločice (S-8, `jezgra/lozinke.py`).

### Prijava vlasnika linkom na e-mail

```mermaid
sequenceDiagram
  actor V as Vlasnik
  participant A as Aplikacija
  participant E as E-mail
  V->>A: POST /vlasnik/prijava/ (e-mail)
  A->>A: ograničenje (po adresi i po IP-u)
  A->>A: zadatak u red: ID korisnika (ili ništa) i adresa potvrde
  A-->>V: uvijek isti odgovor: „Ako je adresa upisana…”
  Note over A,E: pozadinski zadatak (qcluster)
  alt račun postoji i nije administrator
    A->>E: link /vlasnik/potvrda/?sesame=… (15 min, jednokratan)
  end
  V->>A: GET linka iz e-maila
  A-->>V: gumb „Prijavi me” (GET nikoga ne prijavljuje)
  V->>A: POST gumba
  A-->>V: prijava na 30 dana → /vlasnik/ ili /partner/
```

- `django-sesame` (`vlasnik/prijava.py`). Programi za e-poštu znaju sami otvoriti link,
  pa prijava ide tek klikom na gumb (POST).
- E-mail šalje pozadinski zadatak `vlasnik.zadaci.posalji_link_za_prijavu` (S-5): SMTP traje
  i do 20 s, pa bi se po trajanju odgovora vidjelo ima li adresa račun. Zadatak se stavlja u
  red i za nepostojeću adresu (bez korisnika), pa zahtjev u oba slučaja radi iste upite.
  Zadatak dobiva samo ID korisnika i adresu potvrde, a token stvara sam, pa ga nema u
  tablicama reda; uspješan zadatak se ne sprema (`save=False`). Lokalno link stiže samo
  uz pokrenut `qcluster`.
- Administratori (`is_staff`) link ne dobivaju; oni se prijavljuju lozinkom u `/admin/`.
- Korisnik povezan s partnerom nakon prijave ide na `/partner/` (`partneri.views.adresa_nakon_prijave`).

### Vlasnički dio

Svaka adresa ispod `/vlasnik/<KOD>/` ide kroz dekorator `vlasnik.dozvole.vlasnik_groba`:
pogled dobiva objekt `grob`, a ne kod. Prolazi samo kontakt za prijavu tog groba ili
superuser (usluga „pošaljite nam slike, mi postavimo”; svaki njegov ulaz bilježi se u log
`vlasnik.dozvole`). Tuđi i nepostojeći grob daju isti odgovor, 404. Pokojnici, srodnici,
mediji, poruke i zahtjevi uvijek se traže kroz grob (`grob.pokojnici`, ...), nikad samo po
ID-u iz adrese.

Vlasnik uređuje pokojnike (redoslijed, brisanje uz upis imena) i srodnike (živuća osoba
samo ime, uz kvačicu pristanka), mijenja naziv i lozinku groba, odjavljuje sve zapamćene
uređaje (povećanjem `verzija_pristupa`), uključuje javni prikaz uz izričitu potvrdu i
poništava obiteljski link. Oznaku grobnog mjesta i ime vlasnika samo vidi (odluka 19).
Grob ne može obrisati (OP-7).

### Upload → obrada → prikaz

```mermaid
sequenceDiagram
  participant B as Preglednik
  participant A as Django
  participant R as R2 (ili lokalni prijem)
  participant Q as qcluster
  B->>A: POST /vlasnik/KOD/mediji/priprema/<br/>pokojnik_id, naziv, vrsta, velicina
  A->>A: vrsta, veličina, kvota (red groba zaključan)<br/>Medij „čeka upload”
  A-->>B: id, url (PUT, 15 min), poslano_url
  B->>R: PUT datoteke (Content-Type i Content-Length su dio potpisa)
  B->>A: POST poslano_url
  A->>R: head_object: veličina se mora slagati
  A->>A: Medij „u obradi”, async_task(mediji.zadaci.obradi)
  A-->>B: status u_obradi
  Q->>R: preuzmi izvornik ulaz/grob_id/uuid
  Q->>Q: slika: Pillow (WebP, bez EXIF-a i GPS-a)<br/>video: ffprobe + ffmpeg (MP4, 1280 px)
  Q->>R: spremi grobovi/grob_id/uuid.ext, obriši izvornik
  Q->>A: Medij „gotov” (ili „greška”)
  B->>A: profil /g/KOD/id/ (uz provjeru pristupa)
  A-->>B: HTML s potpisanim linkovima (1 sat)
  B->>R: GET slike ili videa
```

Video do 1 GB tako ne prolazi kroz naš poslužitelj. Vlasnički popis medija sam se osvježava
(HTMX: dok je medij u obradi, svakih 5 s samo njegov redak, a cijeli popis nakon slanja). Detalji obrade su u odjeljku
[Pohrana](#obrada-slika-i-videa).

### Knjiga sjećanja i prijave sadržaja

- **Poruka** (`knjiga/views.py`): posjetitelj s pristupom grobu ostavlja ime i tekst.
  Poruka čeka odobrenje vlasnika, a vlasnik dobiva e-mail, najviše jedan na sat po grobu.
  Polje-mamac i ograničenje broja poruka (po IP adresi i po grobu) štite od robota.
- **Vlasnik** (`knjiga/vlasnik.py`) odobrava, odbija ili uklanja poruke. Posjetitelj vidi
  samo odobrene i neskrivene (`knjiga/prikaz.py`).
- **„Prijavi”** postoji uz profil, sliku, video i poruku. Prijava ide nama, a ne obitelji:
  u admin i na `PRIJAVE_EMAIL`. Vlasnik prijave ni prijavitelja ne vidi.
- **Admin** (`knjiga/admin.py`): filtar „Prekoračen rok” za neriješene prijave starije od
  7 dana (odluka 19) i akcija koja sadržaj skriva (`skriven=True`). Skriveni sadržaj nestaje
  s profila, a vlasnik ga ne može vratiti.

### Izvještaj za partnera

```mermaid
flowchart LR
  S["SerijaPlocica<br/>partner, cijena"] --> PL["Plocica"]
  PL -- "aktivacija kopira<br/>partnera na grob" --> G["Grob.partner"]
  G --> I["partneri/izvjestaji.py<br/>mjesec u Europe/Zagreb,<br/>Decimal, ROUND_HALF_UP"]
  I --> AD["Admin: Mjesečni izvještaj<br/>(svi partneri, CSV)"]
  I --> PA["/partner/: samo svoj partner<br/>(iz prijavljenog korisnika)"]
```

- Izvještaj nema svoju tablicu: računa se iz pločica, grobova i serija. Cijena je
  `SerijaPlocica.maloprodajna_cijena` (OP-3), udio partnera je postotak iz `Partner`, a
  dodatni pokojnici u postojećem grobu broje se zasebno (OP-2).
- Partner se uvijek uzima s prijavljenog korisnika, nikad iz adrese. Partner vidi kod
  pločice, datum, naziv groba, oznaku grobnog mjesta, seriju i cijenu, ali ne profile,
  imena pokojnika ni e-mailove.
- CSV je UTF-8 s BOM-om (Excel), a ćelije koje bi Excel izvršio kao formulu se neutraliziraju.

### Izvoz groba u ZIP

Izvoz (`jezgra/izvoz.py`) služi obitelji pri gašenju servisa (odluka 12) i za GDPR
zahtjeve. ZIP ima `podaci.json`, obrađene medije i `index.html` koji se otvara bez
interneta. Sadrži samo ono što vidi posjetitelj s lozinkom: bez hasha lozinke, oznake
grobnog mjesta, napomene administratora, e-mailova, skrivenih medija i neodobrenih poruka.

- naredba `python manage.py izvezi_grob <KOD>` piše ZIP na disk (zadano `izvoz-<KOD>.zip` u
  trenutnoj mapi; taj je uzorak u `.gitignore`, jer je repozitorij javan);
- admin akcija „Izvezi u ZIP” (superuser) pokreće pozadinski zadatak, a link za preuzimanje
  vrijedi 24 sata; izvozi stariji od 7 dana brišu se sami.

### Javni demo (`/demo/`)

Samo uz `DEMO_ULAZ=True` (aplikacija `demo_ulaz`); inače `/demo/` vraća 404, traka se ne
prikazuje, zaštita ne radi ništa, a dnevni zadatak se odmah vraća.

1. `/demo/` pokazuje link na demo grob „Obitelj Kovačić” i njegovu lozinku, neaktiviranu
   demo pločicu s aktivacijskim kodom i dva gumba (POST + CSRF).
2. **Lozinka i aktivacijski kodovi nisu spremljeni u čitljivom obliku.** Uz `DEMO_ULAZ`
   naredba `napuni_demo` ih ne bira slučajno, nego ih izvodi HMAC-om iz `SECRET_KEY`
   (`jezgra.demo.demo_lozinka`, `demo_aktivacijski_kod`). U bazi je i dalje samo hash, a
   stranica vrijednost izračuna i prikaže je samo ako odgovara hashu (provjera se pamti
   po hashu, da stranica ne troši procesor na svaki posjet). Tako ne treba ni zaseban
   model s tajnama ni varijabla `DEMO_LOZINKA`, a vrijednosti ostaju iste nakon svakog
   vraćanja demoa (i na ispisanim demo letcima). Nova `SECRET_KEY` znači nove vrijednosti
   nakon sljedećeg vraćanja.
3. **Gumbi** prijavljuju samo račun s e-mailom iz `demo/sadrzaj.json` (`@example.com`) koji
   je vezan uz partnera s oznakom DEMO, nije administrator ni isključen i nema nijedan grob
   izvan demoa (`demo_ulaz/racuni.py`). Ništa iz zahtjeva ne bira račun. Prijava traje
   2 sata (`DEMO_PRIJAVA_SEKUNDI`), a svaki ulaz broji ograničenje `demo_ulaz`.
4. **Zaštita** (`demo_ulaz.middleware.DemoZastitaMiddleware`) vrijedi za sve demo grobove,
   i za one koje su posjetitelji sami aktivirali na demo pločicama. Isključeno je: upload
   (i u čarobnjaku), odobravanje zahtjeva za pristup (šalje e-mail na upisanu adresu),
   promjena naziva groba (po njemu `napuni_demo` vraća isti kod pločice), lozinke, javnog
   prikaza i obiteljskog linka, odjava uređaja te brisanje pokojnika i medija. Odgovor je
   poruka „U demou nije moguće…” (upload: JSON s poljem `greska`). Uređivanje pokojnika i
   srodnika te odobravanje poruka rade normalno.
5. **Dnevno vraćanje** (`demo_ulaz.zadaci.vrati_demo`, u 4 sata) poziva isti
   `jezgra.demo.napuni` kao naredba: briše samo partnera s oznakom DEMO i ono što visi na
   njemu, a kodove pločica zadržava. Korisnici se ne brišu.

## Model podataka ukratko

Detaljan dijagram i pravila su u [`modeli.md`](modeli.md). Ukratko:

- **Partner** ima **serije pločica**; serija ima **pločice** sa slučajnim kodom od 6 znakova
  i hashom aktivacijskog koda.
- Aktivacijom pločica postaje QR oznaka točno jednog **groba** (jedan-na-jedan). Grob
  ima partnera, lozinku (hash), verziju pristupa, kontakt za prijavu (`Korisnik`) i
  ime vlasnika iz evidencije uprave, odvojeno od kontakta (odluka 19).
- Grob ima jednog ili više **pokojnika**; pokojnik ima **srodnike** (drugi pokojnik ili
  živuća osoba samo s imenom), **medije**, **poruke** u knjizi sjećanja i **prijave**.
- Uz grob su još **obiteljski linkovi**, **zahtjevi za pristup** i **izvozi**.
- `NeuspjeliPokusaj` nije vezan stranim ključem: bilježi vrstu, cilj i IP adresu za
  ograničenje pokušaja.

## Sigurnosna pravila i gdje su u kodu

| Pravilo | Gdje | Testovi |
|---|---|---|
| Lozinka groba i aktivacijski kod samo kao hash; lozinka ≥ 6 znakova | `jezgra/models.py` (`Grob.postavi_lozinku`, `Plocica`), `jezgra/lozinke.py` | `jezgra/tests.py`, `pristup/tests.py` |
| Kodovi i tokeni iz `secrets` (abeceda bez 0/O, 1/I/L) | `jezgra/kodovi.py`, `pristup/models.py` (obiteljski link) | `jezgra/tests.py` |
| Isti odgovor za nepostojeću i neaktiviranu pločicu, za sve vrste pogrešnog aktivacijskog koda i za postojeći i nepostojeći e-mail | `pristup/views.py` (`grob`), `aktivacija/views.py` (`unos_koda`, lažni hash), `vlasnik/views.py` (`prijava`) | `pristup/tests.py`, `aktivacija/tests.py`, `vlasnik/tests.py` |
| Ograničenje pokušaja (lozinka, aktivacija, prijava, zahtjev, poruka, prijava sadržaja); tajna se ne provjerava dok traje blokada | `pristup/ogranicenja.py`, `OGRANICENJA_POKUSAJA` u `config/settings.py` | `pristup/tests.py` i testovi pojedinih aplikacija |
| Prijava u `/admin/` s ograničenjem pokušaja (5 pogrešnih s iste adrese za isto ime u 15 min); korisničko ime se sprema samo kao HMAC otisak | `jezgra/views.py` (`prijava_administratora`), `OGRANICENJA_POKUSAJA["admin"]` | `jezgra/tests_sigurnost.py` |
| Zaključani ekran prikazuje samo naziv groba i partnera; pristup se provjerava prije sadržaja | `pristup/views.py` (`zakljucani_ekran`, `profil`, `slika`), `knjiga/views.py` | `pristup/tests.py` |
| Potpisani kolačić pristupa s verzijom i ID-em obiteljskog linka | `pristup/kolacici.py` | `pristup/tests.py`, `pristup/tests_obiteljski_link.py` |
| Vlasnički dio: tuđi grob je 404; objekti kroz grob | `vlasnik/dozvole.py` (`vlasnik_groba`) | `vlasnik/tests.py` (`vlasnicki_urlovi`), `vlasnik/tests_dozvole.py` |
| Ulaz administratora u tuđi grob se bilježi | `vlasnik/dozvole.py` (`zabiljezi_ulaz_administratora`) | `jezgra/tests_admin.py` |
| Mediji samo potpisanim linkovima; posjetitelj vidi samo `gotov` i `skriven=False`; skriveno vlasnik ne može vratiti | `mediji/pohrana.py`, `mediji/prikaz.py`, `mediji/vlasnik.py`, `knjiga/admin.py` | `mediji/tests/test_pohrana.py`, `mediji/tests/test_prikaz.py` |
| Upload: vrsta, veličina i kvota na poslužitelju; potpis datoteke prije ffmpega | `mediji/kvote.py`, `mediji/upload.py`, `mediji/video.py` | `mediji/tests/test_upload.py` |
| EXIF i GPS se uklanjaju; ffmpeg s argumentima kao listom, uz `timeout`, nad našim UUID putanjama | `mediji/obrada.py`, `mediji/video.py` | `mediji/tests/test_obrada_slika.py`, `mediji/tests/test_obrada_videa.py` |
| Korisnički tekst bez `\|safe`; radnje koje mijenjaju podatke su POST s CSRF tokenom | predlošci u `templates/`, `base.html` (`hx-headers` s CSRF tokenom) | testovi pogleda |
| Živuća osoba samo imenom i srodstvom, uz pristanak; filtrira se u pogledu | `pristup/views.py` (`srodnici_za_prikaz`), `jezgra/izvoz.py` | `pristup/tests.py`, `jezgra/tests_izvoz.py` |
| Oznaka grobnog mjesta nikad posjetiteljima; partner ne vidi profile, imena pokojnika ni e-mailove | `pristup/views.py`, `partneri/views.py`, `partneri/izvjestaji.py` | `partneri/tests_pregled.py` |
| Novac kao `Decimal`; mjesec u zoni `Europe/Zagreb` | `partneri/izvjestaji.py` | `partneri/tests_izvjestaj.py` |
| Bez indeksiranja (`X-Robots-Tag`, `robots.txt`, `<meta name="robots">`); `X-Frame-Options: DENY`; `Referrer-Policy: same-origin` | `jezgra/middleware.py`, `jezgra/views.py`, `config/settings.py`, `templates/base.html` | `jezgra/tests.py` |
| Content-Security-Policy: samo vlastite datoteke (i R2 za medije), bez umetnutih skripti i stilova, bez `eval` | `config/csp.py`, `SECURE_CSP` u `config/settings.py`, `templates/base.html` (`htmx-config`), `config/urls.py` (stranica 500) | `config/tests_csp.py` |
| Link za prijavu iz pozadinskog zadatka; token nije u redu zadataka | `vlasnik/prijava.py`, `vlasnik/zadaci.py` | `vlasnik/tests_s5.py` |
| Korak 2 aktivacije ne otkriva postoji li račun; ograničenje slanja | `aktivacija/servis.py`, `aktivacija/views.py` | `aktivacija/tests_s6.py` |
| Lozinka groba nije česta ni očita, ni naziv groba ni kod pločice | `jezgra/lozinke.py`, `jezgra/forms.py` | `jezgra/tests_lozinka.py` |
| HTTPS, HSTS i sigurni kolačići uz `DEBUG=False`; IP iz `X-Forwarded-For` samo iza proxyja | `config/settings.py` | `config/tests_produkcija.py` |
| Logovi bez tokena, upita, IP adrese i kolačića | `config/dnevnik.py`, `gunicorn.conf.py` | `config/tests_produkcija.py` |
| Lozinke i aktivacijski kodovi se ne ispisuju u izvještajima o greškama | `sensitive_post_parameters` u pogledima | – |
| Javni demo: gumbi prijavljuju samo demo račune (po demo oznaci partnera, nikad po ID-u iz zahtjeva, nikad administratora); u demo grobovima nema uploada, e-mailova, brisanja ni promjene postavki; sve isključeno (404) bez `DEMO_ULAZ` | `demo_ulaz/racuni.py`, `demo_ulaz/middleware.py`, `demo_ulaz/views.py` | `demo_ulaz/tests.py` |

Testovi se pokreću na PostgreSQL-u i SQLite-u u GitHub Actions (`.github/workflows/testovi.yml`).
Sigurnosni testovi pisani su prije koda (pravilo iz `CLAUDE.md`).

Sigurnosni pregled MVP-a (22. 12. 2026.), s nalazima, popravcima, prijedlozima za odluke i
popisom onoga što nije pregledano, je u [`sigurnosni_pregled.md`](sigurnosni_pregled.md).

## Pozadinski zadaci i raspored

`django-q2` s redom čekanja u bazi (postavka `Q_CLUSTER` u `config/settings.py`). Radni
proces se pokreće naredbom `python manage.py qcluster`. Jedan radnik (ffmpeg je zahtjevan),
najdulji zadatak 30 minuta, najviše dva pokušaja. U testovima se zadatak izvršava odmah
(`sync`), bez radnog procesa.

| Zadatak | Pokreće ga | Što radi |
|---|---|---|
| `mediji.zadaci.obradi` | potvrda uploada; admin akcija „Ponovno obradi” | obrada slike ili videa |
| `jezgra.zadaci.izvezi` | admin akcija „Izvezi u ZIP” | izrada ZIP-a groba |
| `vlasnik.zadaci.posalji_link_za_prijavu` | zahtjev na `/vlasnik/prijava/` (i za nepostojeću adresu, bez korisnika) | stvara token i šalje link za prijavu (S-5); uspješan se ne sprema |
| `mediji.zadaci.ocisti_pokusaje` | dnevni raspored | briše stare zapise `NeuspjeliPokusaj` (naredba `ocisti_pokusaje`) |
| `mediji.zadaci.ocisti_nedovrsene` | dnevni raspored | briše medije koji čekaju upload dulje od 24 sata, s datotekama |
| `jezgra.zadaci.obrisi_stare_izvoze` | dnevni raspored | briše izvoze starije od 7 dana i datoteke bez zapisa |
| `demo_ulaz.zadaci.vrati_demo` | dnevni raspored, u 4 sata | samo uz `DEMO_ULAZ=True`: ponovno puni demo (`jezgra.demo.napuni`, isto kao `napuni_demo`) |

Dnevni raspored stvaraju migracije (`mediji/0003`, `jezgra/0005`, `demo_ulaz/0001`). Uspješni i neuspjeli
zadaci vide se u adminu pod *Django Q*.

## Pohrana: lokalno i Cloudflare R2

Slike i videi pokojnika najosjetljiviji su i najskuplji dio sustava (koraci P-26 do P-32).

### Zašto su mediji privatni

Sve na profilu je zadano iza lozinke groba (odluka 5). Kad bi slike imale stalnu
javnu adresu, lozinka ne bi ništa štitila: link iz povijesti preglednika ili
poruke otvarao bi sliku svakome i zauvijek. Zato:

- spremnik u Cloudflare R2 je **privatan**, bez javnog pristupa i bez vlastite domene;
- aplikacija za svaki prikaz izrađuje **potpisani link** (*presigned URL*) koji
  vrijedi **sat vremena** (`MEDIJI_LINK_SEKUNDI`). Potpis računa sama aplikacija
  tajnim ključem, bez poziva prema R2. Link bez potpisa ili nakon isteka R2 odbija;
- link se izrađuje tek nakon provjere pristupa grobu, pri svakom otvaranju profila;
- ključevi datoteka nemaju ime pokojnika ni naziv datoteke od korisnika:
  izvornik je `ulaz/<grob_id>/<uuid>`, a obrađena datoteka `grobovi/<grob_id>/<uuid>.<ext>`.

### Kako radi u kodu

| Dio | Gdje |
|---|---|
| Postavke `STORAGES`, `R2_*`, `MEDIJI_*` | `config/settings.py` |
| Ključevi, potpisani PUT link, `head_object`, lokalna pohrana | `mediji/pohrana.py` |
| Provjere vrste, veličine i kvote | `mediji/kvote.py` |
| Upload: priprema i potvrda slanja | `mediji/upload.py` |
| Obrada slika i videa (pozadinski zadatak) | `mediji/obrada.py`, `mediji/video.py`, `mediji/zadaci.py` |
| Prikaz posjetiteljima i vlasnički popis | `mediji/prikaz.py`, `mediji/vlasnik.py` |
| Brisanje datoteka nakon brisanja medija ili pokojnika | `mediji/signali.py` |
| Skripta za slanje iz preglednika | `static/js/upload.js` |

Uz `R2_BUCKET` u `.env` zadana pohrana je `storages.backends.s3.S3Storage`
(django-storages) s `querystring_auth=True` i `querystring_expire=3600`.
Bez `R2_BUCKET` koristi se `mediji.pohrana.LokalnaPohrana`: mapa `media/`, ali
**bez javnog `MEDIA_URL`-a**. Njezin `url()` vraća potpisan link na pogled
`/mediji/datoteka/<potpis>/`, koji provjerava potpis i rok od sat vremena.

Testovi uvijek koriste lokalnu pohranu, i kad je `R2_BUCKET` upisan u `.env`.

### Lokalni razvoj bez R2

Cijeli tok radi i bez Cloudflare računa:

1. `priprema` vraća link na lokalni prijem `/mediji/prijem/<id>/<token>/` umjesto R2.
   Token je potpisan, vrijedi 15 minuta i vezan je uz točno taj medij, ključ,
   prijavljenu veličinu i vrstu.
2. Preglednik na taj link šalje datoteku metodom PUT, kao što bi slao u R2.
   Prijem odbija drugu veličinu ili vrstu.
3. Prikaz ide kroz `/mediji/datoteka/<potpis>/` (podržava `Range`, zbog Safarija).

Oba lokalna pogleda postoje **samo uz `DEBUG=True` i bez `R2_BUCKET`**. Inače vraćaju 404.
Uz `DEBUG=False` i bez `R2_BUCKET` upload ne radi (provjera `mediji.W001` to javlja).
Isto vrijedi za lokalno preuzimanje izvoza (`/izvozi/<potpis>/`).

### Obrada slika i videa

Radni proces `qcluster` preuzima izvornik u privremenu mapu, obrađuje ga i briše
izvornik iz `ulaz/`.

- **Slika:** Pillow + pillow-heif. Dopušteni formati JPEG, PNG, WebP i HEIF/HEIC.
  Ispravna orijentacija (`exif_transpose`), WebP s duljom stranicom do 2048 px
  (kvaliteta 82) i sličica do 600 px (75), **bez EXIF-a i GPS-a**. Ograničen broj piksela.
- **Video:** ffprobe i ffmpeg s argumentima kao listom, uz `timeout`, nad našom
  putanjom u privremenoj mapi. Prije pokretanja provjerava se potpis datoteke
  (MP4/MOV ili WebM/Matroska), pa ffmpeg dobiva točan demuxer (`-f mov` ili
  `-f matroska`) i `-protocol_whitelist file`. Tako ni zlonamjerna „playlista”
  ne može čitati druge datoteke ni adrese. Najviše 5 minuta po videu i 20 minuta
  po grobu. Izlaz je H.264/AAC MP4 s duljom stranicom do 1280 px i `+faststart`.
- **Kvote po grobu** (odluke 12 i 18, postavke `MEDIJI_*`): 300 slika, 20 minuta videa,
  2 GB ukupno; video do 5 minuta i 1 GB, slika do 30 MB. Računaju se uz zaključan red groba,
  pa dva istovremena uploada ne mogu zajedno prijeći granicu.

## Produkcija

- **Docker slika** (`Dockerfile`): Python 3.13 (kao CI), ffmpeg, zavisnosti, zatim pri
  gradnji `tailwind build` i `collectstatic`; Tailwind program se nakon gradnje briše.
  Proces ne radi kao root. `.dockerignore` drži `.env`, bazu, `media/` i `.git` izvan slike.
- **Pokretanje** (`pokreni.sh`): `migrate`, zatim `qcluster` u pozadinskoj petlji (ako
  stane, ponovno se pokreće za 5 s) i `exec gunicorn config.wsgi`.
- **gunicorn** (`gunicorn.conf.py`): port iz `$PORT`, broj radnika iz `WEB_CONCURRENCY`
  (zadano 2), `timeout` 60 s (upload ne ide kroz web), zapis zahtjeva bez tajni.
- **Statičke datoteke:** WhiteNoise s nazivima s otiskom sadržaja i sažetim kopijama.
- **Postavke** slijede `DEBUG`: uz `DEBUG=False` zadano su uključeni preusmjeravanje na
  HTTPS, sigurni kolačići i HSTS (3600 s). `IZA_PROXYJA=True` uključuje
  `SECURE_PROXY_SSL_HEADER` i čitanje IP adrese iz `X-Forwarded-For` (uz
  `PROXY_BROJ_POSREDNIKA`).
- **Content-Security-Policy** (S-10): Djangov ugrađeni CSP (`ContentSecurityPolicyMiddleware`,
  `SECURE_CSP` iz `config/csp.py`). `default-src`, `script-src` i `style-src` su `'self'`, bez
  `'unsafe-inline'` i `'unsafe-eval'`; `img-src`, `media-src` i `connect-src` uz `'self'`
  dopuštaju R2 endpoint i njegove poddomene kad je `R2_BUCKET` postavljen (prikaz potpisanim
  linkovima i PUT upload); `object-src`, `base-uri` i `frame-ancestors` su `'none'`, a
  `form-action` `'self'`. Predlošci nemaju umetnutih skripti, `onclick=` ni atributa `style`
  (test u `config/tests_csp.py`), HTMX radi bez `eval`-a i bez umetnutih stilova indikatora
  (`<meta name="htmx-config">`). Jedina iznimka je stranica 500: ne učitava CSS, pa smije
  imati umetnute stilove (skripte i dalje ne). Djangove stranice za greške uz `DEBUG=True`
  CSP namjerno nemaju.
- **E-mail** ide kroz Djangovu postavku `MAILERS` (SMTP ako je `EMAIL_HOST` upisan, inače
  ispis u terminal). Greška pri slanju bilježi se u log i ne ruši zahtjev.
  Uz SMTP backend (`config.posta.SmtpBezRezerviranihDomena`) primatelji na rezerviranim
  domenama (`example.com/.net/.org`, `.test`, `.example`, `.invalid`, `.localhost`; RFC 2606
  i 6761) izbacuju se prije slanja i samo se bilježe (domena i broj, bez teksta poruke).
  Vrijedi za svako slanje, i iz pozadinskih zadataka.
- **Render** (`render.yaml`, P-42): web servis iz Dockerfilea i PostgreSQL 18 u Frankfurtu,
  baza dostupna samo iz privatne mreže. Provjera zdravlja `/zdravlje/` (`config/zdravlje.py`)
  vraća 200 ako baza odgovara; međusloj stoji ispred `SecurityMiddleware`, pa ta adresa nije
  preusmjerena na HTTPS. `RENDER_EXTERNAL_HOSTNAME` se dodaje u `ALLOWED_HOSTS` i
  `CSRF_TRUSTED_ORIGINS`, a bez `QR_BAZNI_URL` QR vodi na adresu servisa. Postupak je u
  README-u (*Objava na Render, korak po korak*).
- **Svjesni kompromis:** za demo `qcluster` radi u istom kontejneru kao web. Za pilot ide u
  zaseban servis iz iste slike. Popis varijabli i prihvaćenih upozorenja `check --deploy`
  je u README-u (*Produkcija i Docker*).
- **Javni demo:** `DEMO_ULAZ=True` uključuje `/demo/` i dnevno vraćanje demoa (README,
  *Produkcija i Docker*).
- **Stanje:** slika i postavke su spremni, ali objava na hosting (P-42), R2 i e-mail
  servis još nisu postavljeni.

## Upute za Petra: Cloudflare R2 (još nije napravljeno)

1. Na Cloudflareu otvori račun i u R2 napravi dva spremnika: `vjecnaspomen-dev`
   i `vjecnaspomen-prod`. Lokacija: **EU** (*jurisdiction* EU). **Ne uključuj**
   *Public access* (ni `r2.dev` adresu) ni *Custom domain*.
2. *R2 → Manage API tokens → Create API token*: dopuštenje **Object Read & Write**,
   samo za ta dva spremnika. Zapiši *Access Key ID*, *Secret Access Key* i
   *endpoint* za EU (`https://<account_id>.eu.r2.cloudflarestorage.com`).
3. U `.env` (nikad u Git):
   ```
   R2_BUCKET=vjecnaspomen-dev
   R2_ENDPOINT=https://<account_id>.eu.r2.cloudflarestorage.com
   R2_ACCESS_KEY_ID=...
   R2_SECRET_ACCESS_KEY=...
   ```
4. Na oba spremnika *Settings → CORS policy* zalijepi (adresu demoa zamijeni stvarnom):
   ```json
   [
     {
       "AllowedOrigins": ["http://localhost:8000", "https://vjecnaspomen.onrender.com"],
       "AllowedMethods": ["PUT"],
       "AllowedHeaders": ["Content-Type"],
       "ExposeHeaders": ["ETag"],
       "MaxAgeSeconds": 3600
     }
   ]
   ```
   Za probu s mobitela u kućnoj mreži dodaj i `http://<IP računala>:8000`.
   Prikaz (`<img>`, `<video>`) ne treba CORS.
5. *Settings → Object lifecycle rules*: pravilo „obriši objekte s prefiksom
   `ulaz/` nakon 2 dana”, kao rezerva ako obrada zapne.
6. Provjera (uvjeti P-26 koji traže stvarni R2):
   ```
   python manage.py shell
   >>> from django.core.files.storage import default_storage
   >>> from django.core.files.base import ContentFile
   >>> ime = default_storage.save("grobovi/0/proba.txt", ContentFile(b"proba"))
   >>> default_storage.url(ime)   # mora imati X-Amz-Signature i X-Amz-Expires=3600
   ```
   - datoteka se vidi u spremniku na Cloudflareu;
   - link otvoren u pregledniku radi; isti link bez dijela iza `?` vraća grešku pristupa;
   - link otvoren nakon sat vremena vraća grešku;
   - `>>> default_storage.delete(ime)`.
7. Upload s mobitela (uvjeti P-28 do P-31): na iPhoneu i Androidu pošalji sliku
   (i HEIC) i video od 1–2 minute, provjeri napredak, da su stigli pod `ulaz/`,
   da se nakon obrade prikazuju i da se video reproducira u Safariju i Chromeu.
   Probaj i `curl` s pogrešnom veličinom (`curl -X PUT -H "Content-Type: image/jpeg"
   --data-binary @druga.jpg "<url iz priprema>"`): R2 mora odbiti.
8. Ako se ključevi negdje pojave izvan `.env`, odmah ih poništi na Cloudflareu.
