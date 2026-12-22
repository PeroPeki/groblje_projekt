# Sigurnosni pregled MVP-a

Pregled je napravljen 22. 12. 2026. na grani `agent-dorade` (iz `mvp-integracija`, nakon P-40).
Kod je pregledan ručno, prema 12 pravila iz `CLAUDE.md` i uobičajenim rizicima web aplikacija.
Za svaki popravljeni nalaz najprije je napisan test koji ga pokazuje, a zatim popravak.
Nalazi koji mijenjaju ponašanje proizvoda nisu popravljani, nego čekaju Petrovu odluku.

## Što je pregledano

| Područje | Datoteke | Na što se pazilo |
|---|---|---|
| Postavke i zaglavlja | `config/settings.py`, `config/urls.py`, `config/dnevnik.py`, `gunicorn.conf.py`, `jezgra/middleware.py` | kolačići (`Secure`, `HttpOnly`, `SameSite`), HSTS, `X-Frame-Options`, `Referrer-Policy`, `noindex`, `ALLOWED_HOSTS`, IP iza posrednika, tokeni u zapisima |
| Javni dio | `pristup/` (pogledi, kolačić pristupa, ograničenja, obiteljski link, zahtjev) | isti odgovor za nepostojeću i neaktiviranu pločicu, zaključani ekran prije sadržaja, IDOR preko ID-a pokojnika i medija, predmemorija, ograničenja pokušaja, otvoreno preusmjeravanje |
| Aktivacija | `aktivacija/` | isti odgovor za sve vrste pogrešnog koda, jednako trajanje provjere, sesija čarobnjaka (60 min), preuzimanje tuđeg računa upisom e-maila |
| Vlasnički dio | `vlasnik/`, `mediji/vlasnik.py`, `knjiga/vlasnik.py` | `vlasnik_groba` na svakom URL-u, tuđi grob 404, dohvat kroz grob, POST i CSRF, masovno dodjeljivanje polja, prijava linkom (jednokratna, 15 min, POST na gumb), odjava |
| Mediji | `mediji/` (upload, pohrana, obrada, video, prikaz, signali, admin) | provjera vrste, veličine i kvote na poslužitelju, potpisani PUT i GET linkovi, uklanjanje EXIF-a i GPS-a, ffmpeg (lista argumenata, `timeout`, `-protocol_whitelist file`, zadani demuxer), brisanje datoteka, skriveni mediji |
| Knjiga sjećanja i prijave | `knjiga/` | moderacija, skrivene poruke vlasnik ne vidi ni ne vraća, mamac za robote, ograničenja, e-mail prijavitelja samo u adminu |
| Partner i izvještaji | `partneri/` | partner iz prijavljenog korisnika (ne iz adrese), bez profila, imena pokojnika i e-mailova, CSV injection, `Decimal`, granice mjeseca u `Europe/Zagreb` |
| Admin i izvoz | `jezgra/admin.py`, `jezgra/izvoz.py`, `knjiga/admin.py`, `mediji/admin.py` | hash lozinke se ne prikazuje, izvoz samo za superusera, potpisani link 24 h, sadržaj ZIP-a, zapis ulaza administratora |
| Predlošci i JavaScript | `templates/`, `static/js/` | `|safe`, `mark_safe`, `autoescape off` (samo e-mailovi u običnom tekstu), `innerHTML`, HTMX povijest (`hx-boost`, `hx-push-url`), skrivena polja, oznaka grobnog mjesta, živuće osobe |
| E-mailovi | `templates/emailovi/`, svi pozivi `send_mail` | greška ne ruši zahtjev, e-mail posjetitelja i prijavitelja ne ide vlasniku, prijelom retka u naslovu |
| Git | `.gitignore` | `.env`, mediji, demo kodovi i izvozi ne idu u javni repozitorij |

Provjera pravila iz `CLAUDE.md`: nijedno od 12 pravila nije prekršeno. Nalazi ispod su
rizici koje pravila doslovno ne pokrivaju (S-5 je najbliži pravilu 2: odgovor je isti, ali
ne traje jednako).

## Nalazi

Ozbiljnost: **srednja** (stvaran rizik u produkciji), **niska** (uzak ili teško iskoristiv
rizik), **info** (preporuka ili svjesna odluka koju treba potvrditi).

| # | Ozbiljnost | Gdje | Nalaz | Popravljeno |
|---|---|---|---|---|
| S-1 | niska | `pristup.views.slika` | Veliki prikaz slike nije imao `never_cache` ni `sensitive_post_parameters("lozinka")`, za razliku od profila. Stranica s privatnom slikom mogla je ostati u predmemoriji preglednika na zajedničkom uređaju i nakon „Odjavi sve uređaje”, a lozinka sa zaključanog ekrana na toj adresi mogla je završiti u izvještaju o grešci. | da (`pristup/tests_sigurnost.py`) |
| S-2 | srednja | `/admin/login/` | Prijava u administraciju nije imala ograničenje pokušaja. Superuser vidi sav sadržaj svih grobova i pokreće izvoze, pa je lozinka administratora bila izložena pogađanju. Sada vrijede granice iz `OGRANICENJA_POKUSAJA["admin"]` (5 s iste adrese za isto ime u 15 min, 10 s iste adrese ukupno, 20 za isto ime u sat). Za vrijeme blokade lozinka se ne provjerava, a korisničko ime se ne sprema (HMAC otisak). Nova vrsta pokušaja `admin` traži migraciju `pristup/0005`. | da (`jezgra/tests_sigurnost.py`) |
| S-3 | niska | `mediji.prikaz.za_profil` | Profil je prikazivao bilo koji vidljivi medij na koji pokazuje `Pokojnik.profilna_slika`, i video. Vlasnik to ne može postaviti, ali administrator kroz admin (`raw_id_fields`) može, pa i medij drugog pokojnika. Sada se profilna prikazuje samo kao gotova, neskrivena **slika baš tog pokojnika**, na profilu i na popisu pokojnika. | da (`pristup/tests_profilna.py`) |
| S-4 | niska | `jezgra/management/commands/izvezi_grob.py`, `.gitignore` | Naredba bez `--izlaz` sprema `izvoz-<KOD>.zip` u trenutnu mapu, obično u korijen repozitorija. ZIP sadrži biografije, slike i poruke, a repozitorij je javan, pa bi ga `git add -A` poslao na GitHub. Dodano u `.gitignore` (`izvoz-*.zip`, `izvoz-*.zip.dio`). | da (`pristup/tests_sigurnost.py`) |
| S-5 | niska | `vlasnik.prijava.zatrazi_link_za_prijavu` | Odgovor na prijavu je isti za postojeći i nepostojeći e-mail, ali **traje različito**: za postojeću adresu e-mail se šalje u istom zahtjevu (SMTP, do 20 s). Po vremenu odgovora može se doznati ima li adresa račun, a to otkriva da je netko kupio uslugu (osjetljivo: smrt u obitelji). Ograničenja (3 po adresi i 10 po IP-u u 15 min) to usporavaju, ali ne sprječavaju. | da, riješeno (`vlasnik/tests_s5.py`) |
| S-6 | niska | `aktivacija.views.korak_grob`, `aktivacija/gotovo.html` | Tko ima valjan aktivacijski kod, u koraku 2 može isprobavati e-mail adrese dok ne završi aktivaciju: adresa administratora ili isključenog računa daje posebnu poruku („Ovu adresu nije moguće koristiti”), a završni ekran pokazuje je li adresa već imala račun (`prijavljen`). Isto tako može grob pripisati tuđem računu, što tog korisnika odjavljuje sa svih uređaja (namjerno, vidi `aktivacija/servis.py`). | da, riješeno (`aktivacija/tests_s6.py`) |
| S-7 | info | `OGRANICENJA_POKUSAJA` (`po_cilju`) | Granica po grobu (30 pogrešnih lozinki u sat) vrijedi za sve posjetitelje: tko s više IP adresa namjerno griješi, na sat zaključa upis lozinke za cijelu obitelj (uređaji s kolačićem i obiteljski link i dalje rade). Isto vrijedi za aktivacijski kod (10 na dan), zahtjeve za pristup (20 na dan) i link za prijavu (3 u 15 min za istu adresu: tuđi zahtjevi mogu na kratko blokirati prijavu vlasnika). To je svjesna zamjena pogađanja za dostupnost. | ne, potvrditi |
| S-8 | info | `jezgra/lozinke.py` | Lozinka groba ima samo uvjet duljine (najmanje 6 znakova), pa prolaze i „123456” ili „obitelj”. Uz 30 pokušaja na sat po grobu slaba lozinka može se pogoditi u danima. | da, riješeno (`jezgra/tests_lozinka.py`) |
| S-9 | info | `/g/<KOD>/` (GET) | Otvaranje adrese pločice nema ograničenje. Kod ima 31⁶ ≈ 887 milijuna mogućnosti, pa je slučajno pogađanje sporo, ali aktivirana pločica bez lozinke pokazuje naziv groba i partnera (namjerno, odluka o zaključanom ekranu). Ograničenje bi bilo na razini hostinga (npr. Cloudflare) ili po IP-u za nepostojeće kodove. | ne, potvrditi |
| S-10 | info | cijela aplikacija | Nema zaglavlja `Content-Security-Policy`. Svi korisnički tekstovi se escapiraju i nema `|safe`, pa CSP bi bio druga linija obrane. Django 6.1 ima ugrađen CSP (`SECURE_CSP`); treba provjeriti HTMX (umetnuti stilovi indikatora) i predloške prije uključivanja. | da, riješeno (`config/tests_csp.py`) |
| S-11 | info | potpisani linkovi medija | Link na medij vrijedi sat vremena i nije vezan uz uređaj: proslijeđen link radi do isteka, a medij koji je administrator upravo sakrio vidljiv je kroz već izdane linkove još najviše sat. To je ograničenje potpisanih linkova (odluka 5). | ne, svjesna odluka |
| S-12 | info | e-mailovi vlasniku | Ime i poruka posjetitelja (zahtjev za pristup, knjiga sjećanja) ulaze u e-mail vlasniku kao obični tekst, pa netko može poslati lažni link („kliknite ovdje”). Tekst je bez HTML-a, a e-mail ne sadrži tajne. | ne, info |
| S-13 | info | `PlocicaAdmin` | Hash aktivacijskog koda prikazan je osoblju kao polje samo za čitanje. Hash je PBKDF2 nad 8 znakova iz 31, pa ga je vrlo skupo razbiti, ali osoblju taj podatak ne treba. | ne, info |

Pregled nije našao: IDOR (svi objekti se dohvaćaju kroz grob iz dekoratora ili iz adrese
groba), XSS (nema `|safe` ni `innerHTML` nad korisničkim tekstom; skripte pišu `textContent`),
CSRF (sve izmjene su POST s tokenom; iznimka je samo lokalni prijem uploada, koji radi uz
`DEBUG=True` i potpisani token), otvoreno preusmjeravanje (nijedan pogled ne čita `next` ni
`Referer`), curenje oznake grobnog mjesta, hasha lozinke ili e-mailova u javni dio, izvoz,
JSON ili e-mailove posjetiteljima, prikaz živuće osobe bez pristanka (filtrira se u pogledu i
u izvozu), ni ubacivanje formula u CSV partnera.

## Riješeno nakon pregleda (Petrova odluka, 22. 12. 2026.)

Petar je odobrio popravke S-5, S-6, S-8 i S-10. Kao i prije, testovi su napisani prije koda.

- **S-5, link za prijavu iz pozadine.** `zatrazi_link_za_prijavu` više ne šalje e-mail, nego
  stavlja zadatak `vlasnik.zadaci.posalji_link_za_prijavu` u red (django-q2). Zadatak se
  stavlja **i za nepostojeću adresu** (s `None` umjesto korisnika), pa zahtjev u oba slučaja
  radi iste upite u bazi (test broji upite) i traje jednako, bez SMTP-a. Zadatak dobiva samo
  ID korisnika i adresu stranice potvrde, a token stvara sam: red zadataka (`django_q_ormq`)
  je potpisan, ali ne i šifriran, pa bi token u argumentima bio čitljiv svakome tko vidi bazu.
  Uspješan zadatak se ne sprema (`save=False`), da u bazi ne ostane komu je link poslan.
  Zadatak ponovno provjerava je li račun aktivan i nije li administratorski. Greška pri
  slanju se bilježi i ne ruši ni zahtjev ni zadatak. Lokalno link stiže tek uz pokrenut
  `qcluster`; u testovima je `Q_CLUSTER["sync"]`, pa postojeći testovi e-maila rade.
- **S-6, korak 2 aktivacije.** Adresa administratora, osoblja ili isključenog računa (i
  korisničko ime zauzeto drugim računom) više ne daje posebnu poruku: aktivacija uspijeva
  kao za svaku drugu adresu, ali grob dobiva isključeni račun bez lozinke
  `kontakt-na-cekanju@vjecnaspomen.invalid`, bilješku u `napomena` (s upisanom adresom) i
  upozorenje u zapisu. Administrator tako ne postaje kontakt, a pravi kontakt postavljamo u
  adminu uz potvrdu (odluka 19). **Promjena ponašanja:** nakon aktivacije nitko se više ne
  prijavljuje automatski, ni u novi račun (OP-5 je dosad to radio), jer bi se po tome vidjelo
  je li adresa već imala račun. Čarobnjak se i dalje može dovršiti bez prebacivanja na
  e-poštu (oznaka u sesiji), a završni ekran je isti za sve adrese: prikazuje upisanu adresu i
  gumb „Pošalji mi link za prijavu”. „Uredi sadržaj” vidi samo tko je već bio prijavljen kao
  kontakt tog groba. Budući da nijedna prijava u račun više ne nastaje bez linka iz e-maila,
  dodavanje groba postojećem računu više ne mijenja njegovu lozinku i ne odjavljuje ga.
  Svako slanje koraka 2 (i neispravno) broji nova vrsta pokušaja `aktivacija_korak2`
  (10 s iste IP adrese i 20 za istu pločicu u sat; migracija `pristup/0007`).
- **S-8, slabe lozinke groba.** `jezgra.lozinke.provjeri_snagu_lozinke_groba` odbija
  Djangov popis 20 000 čestih lozinaka, kratki popis riječi koje se uz grob prve pogađaju
  (lozinka, šifra, obitelj, groblje, mama, zagreb… i s brojevima na početku ili kraju),
  nizove (`123456`, `qwertz`, `abcdef`, i unatrag), lozinke s manje od tri različita znaka
  (`111111`, `ababab`) te naziv groba, riječ iz naziva i kod pločice (bez obzira na velika
  slova, dijakritiku i razmake), jer njih vidi svatko tko skenira pločicu. Provjera je u
  `NovaLozinkaGrobaForm`, pa vrijedi za aktivaciju i postavke vlasnika; admin lozinku groba
  ne postavlja. Postojeće lozinke ostaju valjane (provjera na zaključanom ekranu ih ne gleda),
  a `Grob.postavi_lozinku` i naredbe za demo i dalje traže samo duljinu.
- **S-10, Content-Security-Policy.** Uključen Djangov ugrađeni CSP (`SECURE_CSP` iz
  `config/csp.py`, `ContentSecurityPolicyMiddleware`): `default-src 'self'`, `script-src` i
  `style-src` samo `'self'` (bez `'unsafe-inline'` i `'unsafe-eval'`), `img-src`,
  `media-src` i `connect-src` uz `'self'` i R2 endpoint s poddomenama kad je R2 postavljen,
  `object-src`, `base-uri` i `frame-ancestors` `'none'`, `form-action 'self'`. Predlošci već
  nisu imali umetnutih skripti ni `onclick=`; jedini atribut `style` (upozorenje u adminu
  pri stvaranju serije) prešao je u `static/css/admin.css`. HTMX je podešen bez `eval`-a i
  bez umetnutog `<style>` za indikatore (`htmx-config` u `base.html`). Stranica 500 ne
  učitava CSS, pa ima vlastitu politiku koja dopušta samo njezine umetnute stilove. Ručno
  provjereno u pregledniku na lokalnom poslužitelju, bez CSP grešaka u konzoli: zaključani
  ekran i upis lozinke, profil s galerijom i videom (reprodukcija), aktivacija do kraja s
  uploadom slike u koraku 4, vlasnički dio (HTMX: javni prikaz, premještanje slike, upload),
  obiteljski link „Kopiraj”, admin (prijava, popisi, izmjena groba i pokojnika s kalendarom,
  nova serija, izvještaj partnera) i `/demo/`. Gumb „Podijeli” nije provjeren (preglednik
  nema Web Share API), kao ni stvarni R2 i mobitel.

## Prijedlozi za odluke

Prijedlozi za S-5, S-6, S-8 i S-10 su provedeni (odjeljak iznad); ostali još čekaju.

- **S-5:** e-mail s linkom za prijavu slati iz pozadinskog zadatka (`django_q.tasks.async_task`
  s ID-em korisnika; token neka nastane u zadatku, da ne ostane u tablici zadataka). Tada
  odgovor traje jednako za sve adrese. Lokalno bi link stigao tek uz pokrenut `qcluster`.
- **S-6:** u koraku 2 za administratora ili isključen račun pokazati istu poruku kao za
  uspjeh, a grob ostaviti neaktiviran i obavijestiti nas; ili ograničiti broj pokušaja upisa
  e-maila u istoj sesiji čarobnjaka (npr. 5).
- **S-7:** ostaviti granicu po grobu, ali na zaključanom ekranu za vrijeme blokade ponuditi
  „Zatražite pristup” i obiteljski link; ili granicu po grobu podići i osloniti se na granicu
  po IP-u.
- **S-8:** odbijati najčešće lozinke (Djangov `CommonPasswordValidator` već postoji u
  `AUTH_PASSWORD_VALIDATORS` za korisnike) i lozinku jednaku nazivu groba.
- **S-10:** uključiti `SECURE_CSP` s `default-src 'self'` nakon provjere na mobitelu.

## Što nije pregledano

- Stvarni Cloudflare R2 (je li spremnik bez javnog pristupa, CORS za PUT, istek linkova na
  pravom servisu), Render i e-mail servis (SPF, DKIM): računi još ne postoje.
- Ranjivosti u ovisnostima (`requirements.txt`, `static/vendor/htmx.min.js`): `pip-audit` nije
  instaliran, a pregled je rađen bez novih alata.
- Dinamičko testiranje alatima (skeneri, fuzzing uploada), opterećenje i DoS.
- Ponašanje na stvarnim mobitelima (predmemorija Safarija, „Dodaj na početni zaslon”).
- Djangov admin u dubinu (prava osoblja koje nije superuser): pretpostavka je da osoblje
  čine samo Petar i Karlo.
