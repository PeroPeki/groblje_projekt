# Arhitektura: mediji

Slike i videi pokojnika najosjetljiviji su i najskuplji dio sustava. Ovdje je
opisano kako se spremaju, šalju, obrađuju i prikazuju (koraci P-26 do P-32).

## Zašto su mediji privatni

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

## Kako radi u kodu

| Dio | Gdje |
|---|---|
| Postavke `STORAGES`, `R2_*`, `MEDIJI_*` | `config/settings.py` |
| Ključevi, potpisani PUT link, `head_object`, lokalna pohrana | `mediji/pohrana.py` |
| Provjere vrste, veličine i kvote | `mediji/kvote.py` |
| Upload: priprema i potvrda slanja | `mediji/upload.py` |
| Obrada slika i videa (pozadinski zadatak) | `mediji/obrada.py`, `mediji/zadaci.py` |
| Prikaz posjetiteljima i vlasnički popis | `mediji/prikaz.py`, `mediji/vlasnik.py` |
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

## Upload izravno u R2 (P-28)

```
preglednik                         aplikacija                         R2
    | POST /vlasnik/<KOD>/mediji/priprema/  |                          |
    |  {pokojnik_id, naziv, vrsta, velicina} |                          |
    |                  provjera vrste, veličine i kvote (zaključan grob)|
    |<-- {id, url (PUT, 15 min), poslano_url}                           |
    | PUT url (Content-Type, Content-Length su dio potpisa) ----------->|
    | POST poslano_url ---------------------->| head_object ----------->|
    |                                         | veličina se mora slagati|
    |<-- {status: u_obradi}  async_task(mediji.zadaci.obradi)           |
```

Video do 1 GB tako ne prolazi kroz naš poslužitelj.

## Obrada (P-29, P-30)

Radni proces `qcluster` (`django-q2`, red čekanja u PostgreSQL-u) preuzima
izvornik u privremenu mapu, obrađuje ga i briše izvornik iz `ulaz/`.

- **Slika:** Pillow + pillow-heif. Dopušteni formati JPEG, PNG, WebP i HEIF/HEIC.
  Ispravna orijentacija (`exif_transpose`), WebP s duljom stranicom do 2048 px
  (kvaliteta 82) i sličica do 600 px (75), **bez EXIF-a i GPS-a**. Ograničen broj piksela.
- **Video:** ffprobe i ffmpeg s argumentima kao listom, uz `timeout`, nad našom
  putanjom u privremenoj mapi. Prije pokretanja provjerava se potpis datoteke
  (MP4/MOV ili WebM/Matroska), pa ffmpeg dobiva točan demuxer (`-f mov` ili
  `-f matroska`) i `-protocol_whitelist file`. Tako ni zlonamjerna „playlista”
  ne može čitati druge datoteke ni adrese. Najviše 5 minuta po videu i 20 minuta
  po grobu. Izlaz je H.264/AAC MP4 s duljom stranicom do 1280 px i `+faststart`.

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
