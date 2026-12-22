# Modeli podataka

Nazivi prate rječnik pojmova iz `docs/odluke.md`. GitHub ovaj dijagram sam iscrtava.

```mermaid
erDiagram
  Partner ||--o{ SerijaPlocica : ima
  Partner ||--o{ Grob : prodao
  Partner |o--o{ Korisnik : "pregled za partnera"
  SerijaPlocica ||--o{ Plocica : sadrzi
  Plocica ||--o| Grob : "aktivacijom postaje"
  Korisnik ||--o{ Grob : "kontakt za prijavu"
  Grob ||--o{ Pokojnik : "ukopani su"
  Grob ||--o{ ObiteljskiLink : ima
  Grob ||--o{ ZahtjevZaPristup : prima
  Pokojnik ||--o{ Srodnik : ima
  Pokojnik |o--o{ Srodnik : "je srodnik (povezani_pokojnik)"
  Pokojnik ||--o{ Medij : ima
  Pokojnik |o--o| Medij : "profilna slika"
  Pokojnik ||--o{ PorukaSjecanja : prima
  Pokojnik ||--o{ PrijavaSadrzaja : "prijave"
  Medij |o--o{ PrijavaSadrzaja : "prijavljen medij"
  PorukaSjecanja |o--o{ PrijavaSadrzaja : "prijavljena poruka"
  Grob ||--o{ IzvozGroba : "izvozi (P-36)"

  Partner {
    string naziv
    decimal postotak_provizije
    bool aktivan
  }
  SerijaPlocica {
    string oznaka
    int broj_komada
    decimal maloprodajna_cijena
  }
  Plocica {
    string kod "6 znakova"
    string aktivacijski_kod_hash
    string status
  }
  Grob {
    string naziv
    string oznaka_grobnog_mjesta
    string vlasnik_ime
    string lozinka_hash
    int verzija_pristupa
    bool javni_prikaz
    text napomena
    datetime zadnja_obavijest_poruka
  }
  Pokojnik {
    string ime
    string prezime
    date datum_rodjenja
    date datum_smrti
    text biografija
  }
  Srodnik {
    string vrsta_srodstva
    string ime_i_prezime
    bool pristanak_na_prikaz
  }
  Medij {
    string vrsta
    string status
    string kljuc_izvornika
    file datoteka
    file slicica
    int velicina_bajtova
    int trajanje_sekundi
    bool skriven
  }
  PorukaSjecanja {
    string ime_autora
    text tekst
    string status
    bool skrivena
  }
  PrijavaSadrzaja {
    string razlog
    string status
  }
  ObiteljskiLink {
    string token
    bool aktivan
  }
  ZahtjevZaPristup {
    string ime
    string email
    string status
  }
  IzvozGroba {
    string status
    string datoteka
    int velicina_bajtova
    datetime zavrseno
  }
```

Model `NeuspjeliPokusaj` (aplikacija `pristup`) nije vezan stranim ključem: bilježi
vrstu (lozinka ili aktivacija), cilj (ID groba ili kod pločice) i IP adresu, za
zaključavanje nakon više pogrešnih pokušaja (P-13). Granice su u postavci
`OGRANICENJA_POKUSAJA`: za lozinku groba 5 pogrešnih s iste IP adrese u 15 minuta
ili 30 s bilo koje adrese u sat vremena. Blokada traje isto toliko, računajući od zadnjeg pogrešnog pokušaja, i dok traje,
lozinka se uopće ne provjerava. Zapise starije od 24 sata briše naredba `ocisti_pokusaje`.

Ista evidencija broji i poslane linkove za prijavu (vrsta `prijava`, najviše 3 za isti
e-mail u 15 minuta). Kao cilj se sprema otisak adrese s ključem (HMAC), a ne sama adresa. S jedne IP adrese
prolazi najviše 10 zahtjeva u 15 minuta.

Vrsta `demo_ulaz` broji ulaze kroz gumbe na `/demo/` (aplikacija `demo_ulaz`, samo uz
`DEMO_ULAZ=True`): cilj je uloga (`vlasnik` ili `partner`), a granice su 10 ulaza s iste IP
adrese u 15 minuta (za obje uloge zajedno) i 300 u isti demo račun u sat vremena.

Vrsta `admin` broji pogrešne prijave u `/admin/login/` (sigurnosni pregled, S-2): cilj je
otisak korisničkog imena s ključem, a granice su 5 s iste IP adrese za isto ime u 15 minuta,
10 s iste adrese za bilo koja imena u 15 minuta i 20 za isto ime u sat vremena.

Vrsta `aktivacija_korak2` broji svako slanje koraka 2 aktivacije (sigurnosni pregled, S-6),
i ispravno i neispravno: cilj je kod pločice, a granice su 10 s iste IP adrese i 20 za istu
pločicu u sat vremena.

Vrsta `zahtjev` broji poslane zahtjeve za pristup (P-24): najviše 3 s iste IP adrese
za isti grob i 20 po grobu u 24 sata (pomični prozor, ne kalendarski dan). Cilj je ID
groba. Zahtjevi koje odbije polje-mamac (honeypot) ne spremaju se i ne broje.

## Ključne odluke

- **Jedan QR po grobu** (odluka 4). `Plocica` i `Grob` su vezani jedan-na-jedan, a u grobu može biti više pokojnika. Pločica postoji prije groba: izrađuje se u seriji, a grob nastaje tek kad je obitelj aktivira.
- **Vlasnik i kontakt za prijavu su odvojeni** (odluka 19). `vlasnik_ime` je osoba iz evidencije uprave groblja, a `kontakt_za_prijavu` je korisnički račun koji se prijavljuje e-mailom. To ne mora biti ista osoba, npr. kad vlasnik nema e-mail pa grobom upravlja unuka. Ako je u aktivaciji upisana adresa administratora, osoblja ili isključenog računa, grob dobiva isključeni račun `kontakt-na-cekanju@vjecnaspomen.invalid` (`aktivacija.servis.KONTAKT_NA_CEKANJU`) i bilješku u `napomena`; pravi kontakt postavlja administrator (S-6).
- **Partner je i na seriji i na grobu** (odluka 15). Serija određuje kojem je partneru pločica dodijeljena. Pri aktivaciji se partner kopira na grob, pa obračun ostaje točan čak i kad se serija kasnije ispravlja.
- **Tajne su samo hashirane.** Aktivacijski kod i lozinka groba spremaju se preko Djangovog `make_password`, a čitljiv aktivacijski kod postoji samo u ZIP-u koji se preuzme pri stvaranju serije. Token obiteljskog linka ima 32 bajta slučajnosti i ne prikazuje se u adminu.
- **Živući srodnici imaju samo ime** (odluka 3a, GDPR). Ograničenje u bazi traži da srodnik ima **ili** povezanog pokojnika **ili** ime živuće osobe. Za živuće osobe nema polja za datum rođenja, kontakt ni sliku.
- **Brisanje je zaštićeno.** Partner sa serijom i serija s pločicama ne mogu se obrisati (`PROTECT`). Grob u adminu briše samo superuser (OP-7).

## Pristup grobu (P-12)

Sadržaj groba vidi tko ispuni barem jedno:

- grob ima uključen `javni_prikaz`;
- prijavljen je kao kontakt za prijavu tog groba ili kao superuser;
- preglednik ima valjan **kolačić pristupa** `vs_g<id groba>`.

Kolačić nastaje nakon točne lozinke (kasnije i nakon ulaska obiteljskim linkom). Potpisan
je (`SECRET_KEY`), `HttpOnly`, `SameSite=Lax`, u produkciji i `Secure`, a traje 12 mjeseci.
Vrijednost je `<id groba>:<verzija_pristupa>:<id obiteljskog linka ili ->`, bez lozinke.
Povećanje `Grob.verzija_pristupa` zato odjavljuje sve zapamćene uređaje, a poništavanje
obiteljskog linka odjavljuje one koji su ušli preko njega. Logika je u `pristup/kolacici.py`.

Lozinka groba ima najmanje 6 znakova (`jezgra/lozinke.py`), što provjerava i sam
`Grob.postavi_lozinku()`.

## Vlasnički dio (od P-21)

Sve adrese `/vlasnik/<KOD>/...` prolaze kroz dekorator `vlasnik_groba`
(`vlasnik/dozvole.py`): smije samo kontakt za prijavu tog groba ili superuser. Za tuđi
i za nepostojeći grob odgovor je isti, 404. Test `DozvoleTest` obilazi sve te adrese kao
drugi korisnik i pada ako netko doda adresu, a ne doda je na popis u testu.

Vlasnik mijenja naziv i lozinku groba, uključuje javni prikaz (uz izričitu potvrdu) i
odjavljuje zapamćene uređaje. Oznaku grobnog mjesta i ime vlasnika samo vidi.

Superuser ulazi u vlasnički dio svakog groba (usluga „pošaljite nam slike, mi
postavimo”, P-35). Svaki njegov zahtjev u tuđem grobu bilježi se u log
`vlasnik.dozvole` (razina WARNING): korisničko ime, ID, kod i ID groba, adresa i vrijeme.

## Administracija (P-35)

- Popis grobova traži se po kodu, nazivu, vlasniku, e-mailu kontakta, oznaci grobnog
  mjesta i imenu pokojnika. Stupci broj pokojnika, broj slika i minute videa računaju se
  podupitima u istom upitu kao popis (mediji s greškom se ne broje, kao u kvoti), pa broj
  upita ne raste s brojem grobova. Superuser uz svaki grob vidi link „Otvori vlasnički dio”.
- Promjena `kontakt_za_prijavu` traži polje „Razlog promjene i tko je potvrdio” (odluka
  19). Zapis s vremenom, administratorom, starim i novim kontaktom i razlogom dodaje se na
  kraj `Grob.napomena`. Administrator ili isključen račun ne može postati kontakt.
- Mediji: akcija „Ponovno obradi” vraća medij sa statusom `greska` u obradu
  (pozadinski zadatak `mediji.zadaci.obradi`), ako je izvornik još u pohrani.

## Izvoz groba u ZIP (P-36)

Logika je u `jezgra/izvoz.py`. ZIP sadrži `podaci.json`, `mediji/` (obrađene datoteke
gotovih i neskrivenih medija, pod istim UUID imenima kao u pohrani) i `index.html`
(predložak `izvoz/index.html`) koji se otvara bez interneta: samo relativni linkovi, stil
u stranici, bez skripti, sav tekst escapean. U izvozu je ono što vidi posjetitelj s
lozinkom: pokojnici, srodnici po istom pravilu kao na profilu (živuća osoba samo uz
pristanak), odobrene i neskrivene poruke (ime autora, tekst, vrijeme). **Nema** hasha
lozinke, oznake grobnog mjesta, napomene administratora ni ijednog e-maila.

- Naredba `python manage.py izvezi_grob <KOD> [--izlaz putanja.zip] [--prepisi]` piše ZIP
  na disk računala na kojem se pokreće.
- Admin akcija „Izvezi u ZIP” (samo superuser) stvara `IzvozGroba` i pokreće pozadinski
  zadatak `jezgra.zadaci.izvezi`. ZIP ide kroz `default_storage` pod
  `izvozi/<KOD>-<datum>-<slučajni hex>.zip`.
- `IzvozGroba` (status `u_izradi` / `gotov` / `greska`, ključ datoteke, veličina, tko je
  zatražio) vidi samo superuser. Stupac „Preuzimanje” svaki put daje novi potpisani link
  koji vrijedi 24 sata: uz R2 potpisuje ga R2 (`get_object`), a lokalno naš potpis prema
  `/izvozi/<potpis>/`, koji radi samo uz `DEBUG=True` i bez R2 (kao lokalni prikaz medija).
- Dnevni raspored „Brisanje izvoza starijih od 7 dana” (`jezgra.zadaci.obrisi_stare_izvoze`,
  migracija `jezgra/0005`) briše zapise i datoteke starije od 7 dana, i datoteke u
  `izvozi/` koje su ostale bez zapisa (npr. nakon brisanja groba).

## Aktivacija (P-18 do P-20)

Čarobnjak: aktivacijski kod → podaci groba i lozinka → prvi pokojnik → slike.

- Aktivacijski kod se prije provjere normalizira (velika slova, bez razmaka i crtica).
  Pogrešan kod, kod druge pločice, već aktivirana i nepostojeća pločica daju istu poruku.
- Ograničenje: 5 pogrešnih s iste IP adrese na sat i 10 po pločici na dan.
- Grob nastaje u jednoj transakciji uz `select_for_update` nad pločicom
  (`aktivacija/servis.py`), pa dva istovremena zahtjeva stvaraju samo jedan grob.
  Partner se kopira iz serije.
- Ako e-mail kontakta za prijavu još nema račun, račun se stvara (bez lozinke) i osoba
  je odmah prijavljena (OP-5). **Ako račun već postoji, grob mu se dodaje, ali se osoba
  ne prijavljuje**: inače bi svatko s aktivacijskim kodom upisom tuđe adrese ušao u tuđi
  račun. Čarobnjak se tada dovršava preko oznake u sesiji (60 minuta), a vlasnik računa
  dobiva e-mail. Usput se odjavljuju sve stare prijave tog računa, pa pristup gubi i
  netko tko je račun ranije otvorio na tuđu adresu.
- Adresa administratora ili isključenog računa ne može biti kontakt za prijavu.

## Prijava vlasnika (P-17)

Vlasnički dio nema lozinku. Kontakt za prijavu upiše e-mail i dobije link
(`django-sesame`) koji vrijedi 15 minuta i samo jednom. Otvaranje linka prikazuje
gumb „Prijavi me”, a prijavljuje tek klik na njega. Odgovor je isti postojala
adresa u sustavu ili ne. Prijava traje 30 dana. Administratori (`is_staff`) link ne
dobivaju: oni se prijavljuju lozinkom u `/admin/`.

## QR kodovi (P-10)

Link je VELIKIM slovima, s korekcijom pogrešaka H, pa QR koristi alfanumerički način:

| Adresa | QR verzija | Veličina |
|---|---|---|
| `HTTPS://VJECNASPOMEN.HR/G/K7M4QX` | **3** | 29 × 29 modula (odluka 18 ✔) |
| `HTTPS://VJECNASPOMEN.ONRENDER.COM/G/K7M4QX` (demo) | 4 | 33 × 33 modula |
| `HTTP://192.168.1.20:8000/G/K7M4QX` (lokalno) | 3 | 29 × 29 modula |

Slike imaju bijeli rub od 4 modula (`border=4`), koji je obavezan za pouzdano čitanje.
PNG je u mjerilu 10 px po modulu (29 modula + rub = 370 × 370 px), a SVG je vektorski.

### Kako se stvara serija

Admin → *Serije pločica* → **Dodaj**. Upišeš partnera, oznaku (npr. `DEMO-01`), broj komada i cijenu.
Odmah se preuzima `serija-<oznaka>.zip` koji sadrži:

- `kodovi.csv` sa stupcima `kod`, `aktivacijski_kod`, `link`. **Ovo je jedina kopija aktivacijskih kodova.**
- `KOD.svg` i `KOD.png` za svaku pločicu.

QR slike postojećih pločica, bez aktivacijskih kodova, preuzimaju se akcijom
*Preuzmi QR slike* u popisu pločica ili serija.

`ObiteljskiLink` (P-23): grob ima najviše jedan aktivan link (ograničenje
`jedan_aktivan_link_po_grobu` u bazi). Prvi se stvara pri prvom otvaranju postavki
groba (`pristup.obiteljski_link.aktivni_link`). Poništavanje
(`ponisti_i_napravi_novi`) starom linku postavlja `aktivan=False` i `ponisteno_u`, a
odmah stvara novi. Token (`secrets.token_urlsafe(32)`, 43 znaka) traži se po
jedinstvenom polju, uvijek zajedno s grobom iz adrese. Kolačić pristupa sadrži ID
linka, a ne token, pa poništeni link odmah odjavljuje uređaje koji su njime ušli.

### Medij (P-26 do P-31)

- `kljuc_izvornika`: `ulaz/<grob_id>/<uuid>`, poslana datoteka prije obrade. Briše
  se nakon uspješne obrade (i kad je video predug), a ostaje uz grešku koju vrijedi
  ponovno pokušati.
- `datoteka` i `slicica`: `grobovi/<grob_id>/<uuid>.<ext>` (`mediji.pohrana.putanja_medija`),
  bez imena pokojnika i naziva datoteke od korisnika. Slika: WebP do 2048 px i sličica
  do 600 px. Video: MP4 do 1280 px, a `slicica` je kadar u WebP-u.
- `velicina_bajtova`: dok medij čeka upload, prijavljena veličina (rezervira mjesto u
  kvoti); nakon obrade zbroj obrađenih datoteka.
- `trajanje_sekundi`: postavlja se pri obradi videa i broji u 20 minuta po grobu.
- `redoslijed`: novi medij ide na kraj; vlasnik mijenja redoslijed gumbima „Gore” i „Dolje”.
- Kvote se računaju zbrojem preko svih medija groba osim onih s greškom
  (`mediji.kvote.iskoristenost`), uz zaključan red groba.
- Brisanje medija (i pokojnika, kaskadno) briše njegove datoteke iz pohrane nakon commita
  (`mediji/signali.py`).

## Mjesečni izvještaj (P-37)

`partneri/izvjestaji.py` računa izvještaj iz postojećih modela, bez novih tablica
(`partneri.MjesecniIzvjestaj` je proxy model bez tablice, samo za stavku u adminu).
Pločica pripada partneru preko `Grob.partner`. Mjesec se računa u zoni
`Europe/Zagreb`, cijena je `SerijaPlocica.maloprodajna_cijena` (OP-3), a udio partnera
je `ukupno × postotak_provizije / 100`, zaokruženo na cent (`ROUND_HALF_UP`).
Dodatni pokojnik (OP-2) je pokojnik stvoren u tom mjesecu u grobu koji već ima
pokojnika s manjim ID-em.

## Demo podaci (P-40)

Naredba `napuni_demo` (logika u `jezgra/demo.py`, sadržaj u `demo/sadrzaj.json`) ne
dodaje nova polja. Demo partner se prepoznaje po `Partner.napomena` jednakoj
`jezgra.demo.OZNAKA_DEMO`, i samo se on, s njegovim serijama, pločicama i grobovima,
briše pri ponovnom pokretanju. Demo korisnici (`*.demo@example.com`) se ne brišu,
nego ponovno koriste. Kodovi pločica ostaju isti (ispisani demo QR kodovi i dalje
vrijede), a lozinka groba i aktivacijski kodovi nastaju iznova kroz `secrets` i u
bazu idu samo kao hash. `Plocica.aktivirana_u`, `Grob.stvoreno`, `Pokojnik.stvoreno`
i `PorukaSjecanja.stvoreno` postavljaju se u prošlost, da izvještaj i knjiga
sjećanja izgledaju uvjerljivo. Mediji prolaze iste provjere (`mediji.kvote`) i istu
obradu (`mediji.obrada.obradi_medij`) kao upload, ali sinkrono.
