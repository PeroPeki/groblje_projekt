# Studija slučaja: Vječna spomen

> **Nacrt — Petar pregledava prije objave.** Tekst nije objavljen ni linkan iz README-a.
> Dio o dizajnu i testiranju s korisnicima (D-39) još nije napisan. Mjesta koja traže
> Petrovu odluku označena su s **[provjeriti]**.

Web aplikacija uz QR pločicu na grobu: posjetitelj skenira kod, upiše lozinku groba i
otvara digitalnu spomen-stranicu pokojnika. Studentski projekt dvočlanog tima, rađen
kao MVP za portfolio, s izmišljenim podacima.

Razvoj: Petar Car (arhitektura i razvoj). Dizajn i testiranje: drugi član tima. **[provjeriti: potpis drugog dijela]**

## Problem

Obitelji čuvaju fotografije, videe i priče o preminulima razbacane po mobitelima i
društvenim mrežama. Grob je mjesto sjećanja, ali na njemu stanu samo ime i dva datuma.
Dio obitelji živi daleko ili u inozemstvu i grob rijetko posjećuje.

Na tržištu postoje QR pločice za grobove, ali usporedive ponude obično imaju javne
stranice ili godišnju pretplatu. Ovaj projekt polazi od drugačijih pretpostavki:

- **sadržaj je zadano privatan**, iza lozinke groba koju obitelj dijeli usmeno;
- **plaća se jednom**, a cijena uključuje trajno čuvanje sadržaja;
- **prodaje uprava groblja**, u trenutku kad obitelj ionako ugovara ukop.

## Korisnici

| Korisnik | Što mu treba |
|---|---|
| **Posjetitelj** | skenirati kod na grobu i bez instalacije vidjeti profil; rodbina na daljinu ulazi linkom |
| **Obitelj (vlasnik)** | aktivirati pločicu sama, bez šaltera i bez lozinke za račun; jednostavno dodati slike i video s mobitela; odlučiti tko vidi sadržaj |
| **Uprava groblja (partner)** | prodati pločicu bez dodatnog posla i dobiti mjesečni pregled aktivacija |
| **Administrator** | stvarati serije pločica, rješavati prijave sadržaja i obračun, pomoći obitelji koja to ne može sama |

Velik dio budućih korisnika starije je životne dobi, pa je aplikacija prilagođena
prvenstveno mobitelu, a sve forme rade i bez JavaScripta.

## Poslovni model ukratko

Model je B2B2C: uprava groblja nudi uslugu obitelji pri ugovaranju ukopa, naplaćuje je na
svojoj blagajni i zadržava dio cijene. Pločice se izrađuju unaprijed u serijama sa
slučajnim kodovima i drže na zalihi kod uprave. Uz svaku pločicu ide aktivacijski kod na
papiru, koji obitelj dobiva tek uz plaćeni račun. Zato aplikacija u MVP-u nema online
plaćanje: samo bilježi aktivacije, a iz njih nastaje mjesečni obračun po partneru.

Sustav od prvog dana podržava više partnera (groblja), jer je cilj širenje s istim
modelom. Pilot s lokalnim grobljem kao prvim partnerom moguć je tek nakon odluke tima;
do tada se ne vode razgovori s upravama ni izvođačima.

## Ključne odluke i kompromisi

Odluke su donesene prije prvog retka koda, u strukturiranom intervjuu, i zapisane u
[`docs/odluke.md`](odluke.md) (20 numeriranih odluka i rječnik pojmova). Neke od njih:

| Odluka | Zašto | Cijena kompromisa |
|---|---|---|
| **Jedan QR po grobu**, ne po osobi | uprava vodi evidenciju po grobnim mjestima; novi ukop ne traži novu pločicu | stranica groba mora imati popis pokojnika; grob s jednim pokojnikom odmah otvara profil |
| **Sve privatno, jedna lozinka po grobu** | obitelj kontrolira tko vidi sadržaj, a lozinku dijeli usmeno | posjetitelj bez lozinke mora zatražiti pristup; zato postoje obiteljski link i zahtjev za pristup |
| **Prijava vlasnika linkom na e-mail**, bez lozinke | starijim korisnicima lozinka za račun je prepreka | ovisnost o e-mailu; za one koji ga nemaju postoji usluga „pošaljite nam slike, mi postavimo” |
| **Vlasnik i kontakt za prijavu su odvojeni** | profil često vodi unuk ili kći, a vlasnik groba je osoba iz evidencije uprave | dva podatka umjesto jednoga; promjena kontakta traži potvrdu |
| **Kratki trajni kod** od 6 znakova, bez dvosmislenih znakova, link velikim slovima | QR stane u verziju 3 uz najveću korekciju pogrešaka, pa su moduli krupni i trajni | adresa u QR-u izgleda neobično (`HTTPS://.../G/K7M4QX`), pa aplikacija preusmjerava na kanonski oblik |
| **Bez specijaliziranog video servisa** | mjesečna naplata po minuti nije održiva uz jednokratnu cijenu | obradu videa radi vlastiti pozadinski proces s ffmpegom |
| **Jedan Django monolit**, stranice na poslužitelju, HTMX | tim od dvoje, poznata tehnologija, manje pokretnih dijelova | manje „aplikacijskog” osjećaja nego SPA; nadoknađuje se HTMX-om i dodavanjem vlasničkog dijela na početni zaslon (PWA) |
| **Radni proces u istom servisu kao web** (samo za demo) | jedan servis na hostingu manje | obrada videa može usporiti web; za pilot ide u zaseban servis |

## Sigurnost i privatnost

Profil pokojnika sadrži osjetljive obiteljske podatke, pa je sigurnost bila važnija od
brzine razvoja. Pravila su zapisana unaprijed (`CLAUDE.md`, 12 pravila) i provjeravaju
se testovima.

- **Ništa se ne otkriva izvana.** Nepostojeća i neaktivirana pločica daju isti odgovor;
  isto vrijedi za sve vrste pogrešnog aktivacijskog koda i za postojeći i nepostojeći
  e-mail pri prijavi. Za nepostojeću pločicu ipak se računa hash, da se ni po brzini
  odgovora ne vidi koji kodovi postoje.
- **Zaključani ekran** prikazuje samo naziv groba i groblja. Pristup se provjerava prije
  dohvaćanja ičega drugoga.
- **Tajne samo kao hash**, tokeni iz `secrets`, ograničenje pogrešnih pokušaja po IP
  adresi i po cilju (lozinka groba, aktivacijski kod, prijava, prijava u administraciju,
  zahtjevi, poruke i prijave sadržaja).
- **Pamćenje uređaja** potpisanim kolačićem s „verzijom pristupa”: vlasnik jednim klikom
  odjavljuje sve uređaje, a poništeni obiteljski link odmah gubi pristup.
- **Mediji nikad nemaju javnu adresu.** Spremnik je privatan, a svaki prikaz dobiva
  potpisani link koji vrijedi sat vremena. Slikama se uklanjaju EXIF i GPS.
- **Vlasnički dio:** tuđi grob je 404, a ne 403, i svi se objekti traže kroz grob. Test
  obilazi sve vlasničke adrese kao drugi korisnik i pada kad netko doda novu adresu, a
  ne doda je na popis za provjeru.
- **GDPR i dostojanstvo:** živuća osoba prikazuje se samo imenom i srodstvom, uz
  pristanak; poruke u knjizi sjećanja objavljuju se tek uz odobrenje vlasnika; uz svaki
  sadržaj postoji gumb „Prijavi” s rokom odgovora od 7 dana; stranice se ne indeksiraju.
- **Partner ne vidi profile**, imena pokojnika ni e-mailove, samo podatke potrebne za
  obračun. Logovi ne sadrže tokene, IP adrese ni kolačiće.

Na kraju razvoja MVP-a napravljen je zaseban sigurnosni pregled koda
([`docs/sigurnosni_pregled.md`](sigurnosni_pregled.md)). Nijedno od 12 pravila nije bilo
prekršeno; četiri nalaza niske ili srednje ozbiljnosti popravljena su uz test (među njima
ograničenje pokušaja prijave u administraciju), a ostali čekaju odluku ili su zapisani
kao svjesni kompromisi. Pregled ne pokriva stvarne vanjske servise, ovisnosti ni
dinamičko testiranje alatima.

## Arhitektura i tehnologija

Django 6.1 i PostgreSQL 18 (radi i na SQLite-u), HTMX 2, Tailwind CSS 4 bez Node.js-a,
`django-q2` za pozadinske zadatke (red čekanja u bazi, bez Redisa), Cloudflare R2 preko
`django-storages`, Pillow i ffmpeg za obradu medija, Docker, gunicorn i WhiteNoise za
produkciju. Kod je podijeljen na osam Django aplikacija prema odgovornosti (javni
pristup, aktivacija, vlasnički dio, mediji, knjiga sjećanja, partneri...).

Mediji ne prolaze kroz web poslužitelj: preglednik ih šalje izravno u R2 i odande ih
čita, oboje potpisanim linkovima. Lokalno cijeli sustav radi bez ijednog vanjskog servisa.
Dijagrami i detalji: [`docs/arhitektura.md`](arhitektura.md) i [`docs/modeli.md`](modeli.md).

## Tri tehnička izazova

### 1. Video do 1 GB s mobitela, bez opterećenja poslužitelja

Obitelj šalje video izravno s mobitela. Kad bi išao kroz web poslužitelj, jedan bi upload
zauzeo proces na nekoliko minuta. Rješenje ima tri koraka. Aplikacija provjeri vrstu,
veličinu i kvotu groba (uz zaključan red groba, da dva istovremena uploada ne prijeđu
granicu) i vrati potpisani PUT link koji vrijedi 15 minuta i vezan je uz točnu veličinu i
vrstu. Preglednik šalje datoteku izravno u R2. Aplikacija nakon slanja provjeri stvarnu
veličinu i preda obradu pozadinskom procesu.

Obrada je zaseban sigurnosni problem, jer ffmpeg čita gotovo svaki format. Prije
pokretanja provjerava se potpis datoteke, ffmpeg dobiva točan demuxer i smije raditi samo
s lokalnom datotekom, uvijek s argumentima kao listom i vremenskim ograničenjem. Tako ni
zlonamjerna „playlista” ne može čitati druge datoteke ni adrese. Izlaz je MP4 koji
reproduciraju Safari i Chrome.

### 2. Privatnost bez kompliciranja posjeta

Posjetitelj na groblju ne smije morati otvarati račun, a sadržaj ipak mora biti zaštićen.
Odabrana je jedna lozinka po grobu, uz potpisani kolačić koji uređaj pamti 12 mjeseci.
Kolačić ne sadrži lozinku, nego ID groba, verziju pristupa i ID obiteljskog linka, pa
vlasnik može opozvati pristup bez mijenjanja lozinke. Rodbina na daljinu dobiva obiteljski
link; nakon ulaska token se uklanja iz adresne trake. Tko nema ni jedno ni drugo, šalje
zahtjev vlasniku, koji jednim klikom odgovara obiteljskim linkom.

### 3. Aktivacija bez online plaćanja i obračun po partneru

Pločica postoji prije groba: izrađuje se u seriji, a grob nastaje tek kad je obitelj
aktivira. Aktivacijski kodovi u bazi su samo kao hash, a čitljivi postoje jedino u ZIP-u
koji se preuzme pri stvaranju serije. Grob nastaje u jednoj transakciji uz zaključavanje
pločice, pa dva istovremena pokušaja stvaraju samo jedan grob. Partner se pri aktivaciji
kopira sa serije na grob, pa obračun ostaje točan i kad se serija kasnije ispravi.

Usput je riješen i suptilan problem: tko ima aktivacijski kod, upisom tuđe e-mail adrese
ne smije ući u tuđi račun. Postojeći račun zato dobiva grob, ali se ne prijavljuje, nego
vlasnik računa dobiva e-mail.

Mjesečni izvještaj računa se iz postojećih podataka: novac je `Decimal`, granice mjeseca
računaju se u zoni `Europe/Zagreb` (aktivacija 31. u 23:30 pripada tom mjesecu), a CSV je
zaštićen od ćelija koje bi Excel izvršio kao formulu.

## Kako je rađeno

1. **Odluke prije koda.** Proizvod, poslovni model i tehnologija dogovoreni su u
   strukturiranom intervjuu i zapisani u `docs/odluke.md`, zajedno s rječnikom pojmova.
   Isti se pojmovi koriste u kodu (`Grob`, `Pokojnik`, `Plocica`...).
2. **Plan po koracima.** Iz odluka su nastala dva plana rada (`docs/plan/`): 47 razvojnih
   koraka i 39 koraka dizajna i testiranja. Svaki korak ima upute, procjenu u satima i
   uvjete „Gotovo kada”. Otvorena pitanja zapisana su s prijedlogom odluke.
3. **Razvoj uz AI agente.** Kod je velikim dijelom napisan uz pomoć AI agenata (Claude
   Code). Agenti rade po koracima iz plana i pravilima iz `CLAUDE.md`, svaki u svojoj Git
   grani i radnoj mapi (*worktree*), s vlastitom bazom, pa je više koraka moglo teći
   paralelno. Grane se spajaju u zajedničku integracijsku granu. Odluke o proizvodu,
   zadavanje koraka i spajanje ostali su na Petru; nakon dijela koraka slijedio je pregled
   koda i zaseban commit s popravcima. **[provjeriti: točan opis Petrove uloge u pregledu
   i koliko je koda pisano ručno]**
4. **Testovi kao mjerilo.** Svaki uvjet „Gotovo kada” koji se može automatizirati dobio je
   test, a sigurnosni testovi pisani su prije koda. GitHub Actions pokreće sve testove na
   PostgreSQL-u i SQLite-u. Kvačica „gotovo” stavlja se tek kad su ispunjeni svi uvjeti,
   uključujući one koji traže stvarni mobitel ili servis.

## Rezultati (stanje 22. prosinca 2026.)

- **484 automatska testa**, koji prolaze na PostgreSQL-u i na SQLite-u (na SQLite-u se 3
  preskaču jer traže zaključavanje redaka u bazi).
- Približno **6 900 redaka** Pythona bez testova i migracija, približno **6 000 redaka**
  testova i 59 predložaka.
- Od **47 razvojnih koraka**, **25 je označeno gotovima**. Kod postoji i za većinu ostalih
  koraka do produkcijske Docker slike (P-41), ali njihovi uvjeti traže provjeru koja još
  nije napravljena: na stvarnom mobitelu, u GitHub Actions, s Cloudflare R2, u Dockeru ili
  s osobom koja ne zna projekt.
- Lokalno radi cijeli tok: QR → lozinka → profil, aktivacija pločice od početka do kraja,
  upload i obrada slika i videa, knjiga sjećanja s odobravanjem, admin sa serijama
  pločica i mjesečnim izvještajem, pregled za partnera, izvoz groba u ZIP i demo podaci
  jednom naredbom.
- Repozitorij je javan, bez licence („Sva prava pridržana”) i bez tajni u Gitu.

## Što još nije gotovo

MVP nije završen. Nije napravljeno ili nije provjereno:

- **javni demo** na hostingu (P-42) i postavljanje Cloudflare R2 i e-mail servisa;
- **provjera na stvarnim mobitelima** (iPhone i Android): skeniranje, upload, video,
  dodavanje na početni zaslon;
- **pravi dizajn**: predlošci su privremeni, funkcionalni i čitljivi na mobitelu, ali bez
  vizualnog identiteta (to je dizajnerski dio posla);
- **testiranje sa stvarnim korisnicima**, uključujući starije osobe;
- **ispisani demo QR kodovi** i provjera svih mjerila uspjeha MVP-a (P-44);
- **snimke zaslona i video demo** za README;
- **otvorena sigurnosna pitanja** iz sigurnosnog pregleda koja čekaju odluku;
- domena `vjecnaspomen.hr` nije registrirana.

## Što bi se moglo napraviti drugačije

**[provjeriti: ovo su prijedlozi za Petrovu refleksiju, ne njegovi zaključci]**

- **Ranije spojiti stvarne servise.** R2, hosting i e-mail odgođeni su da bi razvoj
  radio bez računa i troškova. To je ubrzalo rad, ali su se provjere na stvarnim
  servisima nagomilale na kraju.
- **Ranije na mobitel.** Uvjeti koji traže stvarni uređaj čekaju zajedno; ranija proba
  na mobitelu otkrila bi probleme upotrebljivosti prije pravog dizajna.
- **Manje paralelnih grana odjednom.** Paralelni rad agenata ubrzava razvoj, ali svako
  spajanje u zajedničke datoteke (postavke, URL-ovi, dokumentacija) traži pažljiv pregled.

## Što dalje

Faza 2 iz [`docs/odluke.md`](odluke.md); ništa od toga nije u MVP-u:

- **urednik**, član obitelji kojeg vlasnik pozove;
- **interaktivno obiteljsko stablo** kroz više generacija;
- **audio, vremenska crta života, virtualna svijeća, podsjetnici na godišnjice**;
- **online plaćanje**, npr. za dodatnu pohranu kao jednokratnu nadoplatu;
- **njemački i engleski** (tekstovi su od početka spremni za prijevod);
- **klesari kao prodajni kanal** i izravna narudžba za postojeće grobove;
- uz eventualni pilot: integracija s programom uprave groblja i karta groblja, nativna
  aplikacija za vlasnike (obavijesti), zaseban radni proces, sigurnosne kopije i praćenje
  grešaka.

---

© 2026. Sva prava pridržana.
