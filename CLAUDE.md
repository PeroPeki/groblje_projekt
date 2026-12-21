# Vječna spomen: upute za agente

Web aplikacija uz QR pločicu na grobu. Posjetitelj skenira kod, upiše lozinku groba i vidi profil pokojnika. Obitelj pločicu aktivira čarobnjakom i uređuje sadržaj u vlasničkom dijelu. Uprava groblja (partner) prodaje pločice i vidi izvještaj o aktivacijama.

Cilj je MVP za portfolio s izmišljenim podacima. Sigurnost i urednost važnije su od brzine.

## Što čitati

1. Ovaj dokument, cijeli.
2. `docs/odluke.md`: dogovorene odluke o proizvodu (rezultat intervjua) i rječnik. **Izvor istine o tome što gradimo.** Ne mijenjaj ih bez Petra.
3. `docs/plan/petar.md`: odjeljak svakog svog koraka `P-xx` (upute, „Gotovo kada”, česte greške) i „Otvorena pitanja”. Za OP-1 do OP-9 vrijedi prijedlog iz tablice.
4. `docs/predlosci.md` i `docs/modeli.md`: predlošci, varijable i modeli.
5. Kod aplikacije koju mijenjaš, zajedno s testovima.

Lokalno, izvan Gita, postoji i `upute.md` u glavnoj mapi projekta: opširniji priručnik, s napomenama po koracima u odjeljku 12. Odjeljak 3 (stanje) i pravila o PR-ovima u njemu su zastarjeli.

Kad se izvori razlikuju: odluke → ovaj dokument → plan. Primjeri koda u planu pisani su prije koda, pa nazive uvijek provjeri u kodu.

## Granice posla

- Agenti rade korake `P-xx`. Karlove korake `D-xx` (Figma, vizualni identitet, pravi predlošci, testiranje s ljudima) **ne radimo i ne čekamo**.
- Predlošci su privremeni: funkcionalni, čitljivi na mobitelu, bez dizajniranja. `tailwind/ulaz.css` se ne dira.
- Izvan MVP-a, ne radi ni usput: urednik, vizualno stablo, audio, svijeća, podsjetnici, karta, NFC, plaćanje, SMS, nativna aplikacija, prijevodi, white-label.
- Račune, plaćanja i tajne (Cloudflare R2, Render, e-mail servis, domena) rješava Petar. Kod mora raditi lokalno i bez njih.

## Stack

Python 3.14 lokalno, 3.13 u CI-ju (ne koristi mogućnosti samo iz 3.14). Django 6.1, PostgreSQL 18 (mora raditi i na SQLite-u), HTMX 2, Tailwind 4 preko `django-tailwind-cli`, bez Node.js-a i CDN-a. Novi paket samo ako ga plan traži, s fiksnom verzijom u `requirements.txt`.

| Mapa | Sadržaj |
|---|---|
| `config/` | postavke i glavni URL-ovi |
| `korisnici/` | model `Korisnik` (jedinstveni e-mail, FK `partner`) |
| `jezgra/` | Partner, SerijaPlocica, Plocica, Grob, Pokojnik, Srodnik; admin, kodovi, QR |
| `pristup/` | javni dio `/g/<KOD>/`, lozinka, kolačić pristupa, ograničenja pokušaja, obiteljski link, zahtjevi |
| `aktivacija/` | čarobnjak u 4 koraka |
| `vlasnik/` | prijava linkom, grobovi, postavke, pokojnici i srodnici |
| `mediji/` | slike i video |
| `knjiga/` | knjiga sjećanja i prijave sadržaja |
| `templates/`, `static/` | svi predlošci i statičke datoteke |

Koristi postojeće:
- `pristup.kolacici.ima_pristup(request, grob)` i `dodijeli_pristup(response, grob, link=None)`;
- `pristup.ogranicenja`: `ip_posjetitelja`, `je_zakljucano`, `zabiljezi_neuspjeh`, `odgovor_blokade`; granice su u `OGRANICENJA_POKUSAJA` u postavkama;
- `vlasnik.dozvole.vlasnik_groba`: pogled dobiva `grob` umjesto koda;
- `pristup.urls.KOD`, `jezgra.kodovi`, `aktivacija/_forma_polja.html`.

Veze: `grob.pokojnici`, `grob.obiteljski_linkovi`, `grob.zahtjevi_za_pristup`, `pokojnik.srodnici`, `pokojnik.mediji`, `pokojnik.poruke`, `pokojnik.prijave`, `serija.plocice`, `partner.serije`, `partner.grobovi`, `korisnik.grobovi`, `plocica.grob`.

E-mail ide kroz Djangovu postavku `MAILERS`, a ne `EMAIL_BACKEND`. Greška pri slanju ne smije srušiti zahtjev.

## Sigurnost: pravila koja se ne krše

1. Lozinke i aktivacijski kodovi spremaju se samo kao hash. Tokeni nastaju kroz `secrets`.
2. Nepostojeća i neaktivirana pločica daju isti odgovor. Isto vrijedi za sve vrste pogrešnog aktivacijskog koda te za postojeći i nepostojeći e-mail pri prijavi.
3. Zaključani ekran prikazuje samo naziv groba i partnera. Pristup se provjerava prije dohvaćanja sadržaja.
4. Sve pod `/vlasnik/<KOD>/` ide kroz `vlasnik_groba`; tuđi grob je 404, ne 403. Objekte dohvaćaj kroz grob (`grob.pokojnici`), nikad samo po ID-u iz adrese.
5. Svaki novi vlasnički URL dodaj u `vlasnicki_urlovi` u `vlasnik/tests.py`.
6. Mediji se prikazuju samo potpisanim, vremenski ograničenim linkovima, a posjetitelj vidi samo `gotov` i `skriven=False`. Sadržaj koji je sakrio administrator vlasnik ne može vratiti.
7. Upload: vrsta, veličina i kvota provjeravaju se na poslužitelju. EXIF i GPS se uklanjaju. ffmpeg dobiva argumente kao listu, uz `timeout`, nad našim UUID putanjama.
8. Korisnički tekst nikad ne ide kroz `|safe`.
9. Radnje koje mijenjaju podatke su POST s `{% csrf_token %}`.
10. Živuća osoba prikazuje se samo imenom i srodstvom, uz `pristanak_na_prikaz`. Filtrira se u pogledu, ne u predlošku.
11. `oznaka_grobnog_mjesta` se posjetiteljima nikad ne prikazuje. Partner ne vidi profile, imena pokojnika ni e-mailove kontakata.
12. Novac je `Decimal`. Granice mjeseca računaju se u zoni `Europe/Zagreb`.

## Stil

- Hrvatski nazivi iz rječnika, u kodu bez dijakritike. Komentari kratki, na hrvatskom, i objašnjavaju zašto.
- Svaki tekst za korisnika ide kroz `{% translate %}`, `{% blocktranslate %}` ili `gettext`. Jezik je jednostavan, uz obraćanje s „Vi”.
- Male, ciljane promjene. Prati uzorke koji već postoje, ne preuređuj tuđi kod.
- Predložak na vrhu ima komentar s varijablama. HTMX dijelovi počinju s `_` i koriste se i pri punom prikazu. HTMX ne umeće odgovore 4xx, pa greške forme za HTMX idu sa statusom 200. Obična forma mora raditi i bez HTMX-a.

## Provjera prije commita

```
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test
```

- Svaki uvjet „Gotovo kada” koji se može automatizirati dobiva test. Sigurnosne testove piši prije koda.
- Testovi ne šalju stvarne e-mailove, ne zovu vanjske servise i ne koriste `sleep`.
- Uz kod ažuriraj `docs/predlosci.md`, `docs/modeli.md`, `README.md` i `.env.example`, ako ih promjena dira.
- Kvačicu u `docs/plan/petar.md` stavi samo ako su ispunjeni **svi** uvjeti. Što nije provjereno na stvarnom mobitelu ili servisu, ne prikazuj kao provjereno.

## Git, tajne i privatnost

- Repozitorij je **javan**. `.env`, ključevi, lozinke i aktivacijski kodovi nikad ne idu u Git ni u ispis.
- Demo i testni podaci su izmišljeni, e-mailovi na `@example.com`. Stvarno groblje ne spominji u kodu, demou, README-u ni studiji slučaja.
- Ne dodaj `LICENSE`. Ne radi push, PR ni spajanje u `main` ako to nije izričito u tvom zadatku. Bez `--no-verify`.
- Commit poruke su na hrvatskom i počinju ID-om koraka: „P-23: obiteljski link”.

## Paralelni rad

- Svaki agent radi samo u svom worktreeju, na svojoj grani, sa svojim `.venv`, `.env` i bazom. Svaku naredbu pokreći u toj mapi i koristi apsolutne putanje. Glavnu mapu i tuđe worktreeje ne diraj.
- Grane se spajaju u `mvp-integracija`. To radi koordinator.
- Mijenjaj samo aplikacije iz svog zadatka. U zajedničkim datotekama (`config/settings.py`, `config/urls.py`, `vlasnik/urls.py`, `vlasnik/tests.py`, `docs/*`, `requirements.txt`) samo dodaj svoje retke, bez preslagivanja.
- Migracije stvaraj samo za aplikacije iz svog zadatka. Trebaš li promjenu tuđeg modela, zapiši to u izvještaj.
- Nove testove stavljaj u zasebnu datoteku, npr. `vlasnik/tests_pokojnici.py`.
- Ako nešto blokira korak, dovrši što možeš, zapiši što nedostaje i prijeđi na sljedeći.
