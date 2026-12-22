"""
Postavke Django projekta „Vječna spomen”.

Sve tajne i vrijednosti koje ovise o okruženju (računalo, hosting) čitaju se
iz datoteke .env. Primjer je u .env.example.
"""

import sys
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
# Render sam postavlja RENDER_EXTERNAL_HOSTNAME (npr. vjecnaspomen.onrender.com), pa
# adresu servisa ne treba upisivati ručno (P-42). Vlastita domena ide u ALLOWED_HOSTS.
RENDER_EXTERNAL_HOSTNAME = env("RENDER_EXTERNAL_HOSTNAME", default="")
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)


# Aplikacije

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # vanjski paketi
    "django_tailwind_cli",
    "django_htmx",
    "django_q",
    # naše aplikacije
    "korisnici",
    "jezgra",
    "pristup",
    "mediji",
    "knjiga",
    "vlasnik",
    "aktivacija",
    "partneri",
    "demo_ulaz",
]

MIDDLEWARE = [
    # Prvi na popisu, da zaglavlje dobiju i odgovori koje stvore ostali međuslojevi
    # (preusmjeravanja, greške).
    "jezgra.middleware.NoIndexMiddleware",
    # CSP (S-10) odmah iza, da zaglavlje dobiju i odgovori ostalih međuslojeva.
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    # Provjera zdravlja za hosting (P-42): ispred SecurityMiddlewarea, bez preusmjeravanja na HTTPS.
    "config.zdravlje.ZdravljeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Statičke datoteke u produkciji (P-41): odmah ispod SecurityMiddleware, kako traži WhiteNoise.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    # Javni demo: u demo grobovima nema uploada, e-mailova ni radnji koje bi ga pokvarile.
    "demo_ulaz.middleware.DemoZastitaMiddleware",
]

# Sigurnosna zaglavlja (P-15). Ovo su i Djangove zadane vrijednosti; ovdje su
# zapisane izričito, da ih buduća promjena Djanga ne ukine neprimjetno.
X_FRAME_OPTIONS = "DENY"  # stranica se ne može ugraditi u tuđi <iframe>
SECURE_CONTENT_TYPE_NOSNIFF = True
# Adresa s tokenom obiteljskog linka ne smije se poslati drugim stranicama.
SECURE_REFERRER_POLICY = "same-origin"

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "demo_ulaz.konteksti.demo_traka",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Baza podataka (adresa baze dolazi iz .env)

DATABASES = {"default": env.db("DATABASE_URL")}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Korisnici i lozinke

AUTH_USER_MODEL = "korisnici.Korisnik"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# SAMO u testovima: brzi hasher, da testovi ne troše sekunde na svaku lozinku.
# Na poslužitelju se ova grana nikad ne izvršava (tamo se ne pokreće "manage.py test").
if "test" in sys.argv[1:2]:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


# Jezik i vrijeme

LANGUAGE_CODE = "hr"
TIME_ZONE = "Europe/Zagreb"
USE_I18N = True
USE_TZ = True


# Statičke datoteke (CSS, JavaScript, slike)

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
# Ovdje collectstatic skuplja datoteke za produkciju (Dockerfile); mapa nije u Gitu.
STATIC_ROOT = BASE_DIR / "staticfiles"

# Tailwind: ulaz.css pišemo mi, izlaz.css generira Tailwind (nije u Gitu).
TAILWIND_CLI_SRC_CSS = "tailwind/ulaz.css"
TAILWIND_CLI_DIST_CSS = "css/izlaz.css"
TAILWIND_CLI_VERSION = "4.3.4"  # ista verzija za oba člana tima


# Učitane datoteke (lokalno u mapi media/, koja nije u Gitu; u produkciji R2, P-26)

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Mediji su privatni (odluka 5): prikazuju se samo potpisanim linkovima koji
# vrijede sat vremena, a upload ide izravno u R2 potpisanim PUT linkom.
# Bez R2_BUCKET koristi se lokalna mapa media/ s potpisanim linkovima prema
# našem pogledu, koji radi samo uz DEBUG=True (mediji/pohrana.py).
R2_BUCKET = env("R2_BUCKET", default="")
if "test" in sys.argv[1:2]:
    R2_BUCKET = ""  # testovi nikad ne zovu stvarni R2, ni kad je upisan u .env
R2_ENDPOINT = env("R2_ENDPOINT", default="")
R2_ACCESS_KEY_ID = env("R2_ACCESS_KEY_ID", default="")
R2_SECRET_ACCESS_KEY = env("R2_SECRET_ACCESS_KEY", default="")
# Content-Security-Policy (sigurnosni pregled, S-10): samo naše datoteke i R2 za medije.
from config.csp import politika as _csp_politika  # noqa: E402

SECURE_CSP = _csp_politika(R2_ENDPOINT if R2_BUCKET else "")
MEDIJI_LINK_SEKUNDI = 3600  # potpisani link za prikaz
MEDIJI_UPLOAD_LINK_SEKUNDI = 15 * 60  # potpisani link za slanje (PUT)

if R2_BUCKET:
    from botocore.config import Config as _BotoConfig

    _POHRANA = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": R2_BUCKET,
            "endpoint_url": R2_ENDPOINT,
            "access_key": R2_ACCESS_KEY_ID,
            "secret_key": R2_SECRET_ACCESS_KEY,
            "region_name": "auto",
            # Uz client_config django-storages ne čita signature_version, pa je i ovdje.
            # Kontrolne zbrojeve boto3 šalje samo kad ih S3 traži: R2 ih ne podržava sve.
            "client_config": _BotoConfig(
                signature_version="s3v4",
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
            "signature_version": "s3v4",
            "querystring_auth": True,  # samo potpisani linkovi
            "querystring_expire": MEDIJI_LINK_SEKUNDI,
            "file_overwrite": False,
            "default_acl": None,
            # Bez custom_domain: s njim bi django-storages vraćao nepotpisane linkove.
        },
    }
else:
    _POHRANA = {"BACKEND": "mediji.pohrana.LokalnaPohrana"}

STORAGES = {
    "default": _POHRANA,
    # WhiteNoise (P-41): nazivi s otiskom sadržaja (izlaz.3f2a9c.css) i sažete kopije,
    # pa ih preglednik smije dugo pamtiti. Popis naziva nastaje u collectstatic.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
if "test" in sys.argv[1:2]:
    # Testovi ne pokreću collectstatic, a bez popisa naziva {% static %} uz DEBUG=False javlja grešku.
    STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}
    # WhiteNoise tada datoteke traži u static/, kao u razvoju, a ne u (praznom) STATIC_ROOT.
    WHITENOISE_AUTOREFRESH = True
# Manifest za početni zaslon (P-39): WhiteNoise ga inače šalje kao application/octet-stream.
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}


# Ograničenja medija (odluke 12 i 18). Mijenjaju se samo ovdje.

MEDIJI_MAX_SLIKA_PO_GROBU = 300
MEDIJI_MAX_VIDEO_SEKUNDI_PO_GROBU = 20 * 60
MEDIJI_MAX_BAJTOVA_PO_GROBU = 2 * 1024**3
MEDIJI_MAX_VIDEO_SEKUNDI = 5 * 60
MEDIJI_MAX_VIDEO_BAJTOVA = 1024**3
MEDIJI_MAX_SLIKA_BAJTOVA = 30 * 1024**2  # tehnička odluka: dovoljno za HEIC/JPEG s mobitela
MEDIJI_MAX_STRANICA_SLIKE_PX = 2048


# Pozadinski zadaci (P-27): django-q2 s redom čekanja u PostgreSQL-u, bez Redisa.
# Lokalno se radni proces pokreće naredbom `python manage.py qcluster`.

Q_CLUSTER = {
    "name": "vjecnaspomen",
    "orm": "default",
    "workers": 1,  # ffmpeg je zahtjevan: jedan posao odjednom
    "timeout": 1800,  # 30 minuta za najdulji video
    "retry": 2000,  # mora biti veće od timeouta, inače se dugi zadatak pokrene dvaput
    "max_attempts": 2,
    "catch_up": False,  # nakon pauze raspored ne nadoknađuje propuštena pokretanja
}
if "test" in sys.argv[1:2]:
    Q_CLUSTER["sync"] = True  # u testovima se zadatak izvrši odmah, bez qclustera

# Putanje do ffmpeg i ffprobe (P-30). Zadano se traže u PATH-u.
FFMPEG = env("FFMPEG", default="ffmpeg")
FFPROBE = env("FFPROBE", default="ffprobe")


# Ograničenje pogrešnih pokušaja (odluka 5, pristup/ogranicenja.py).
# Svaka granica je (najviše neuspjeha, u koliko minuta); toliko traje i blokada.

OGRANICENJA_POKUSAJA = {
    "lozinka": {
        "po_ip": (5, 15),  # ista IP adresa i isti grob
        "po_cilju": (30, 60),  # isti grob, s bilo koje adrese
    },
    # Aktivacijski kod: 5 pogrešnih s iste IP adrese na sat, 10 po pločici na dan (P-18).
    "aktivacija": {"po_ip": (5, 60), "po_cilju": (10, 24 * 60)},
    # Linkovi za prijavu: najviše 3 za isti e-mail u 15 minuta (P-17).
    # S jedne IP adrese najviše 10 zahtjeva u 15 minuta, na koje god adrese.
    "prijava": {"po_ip": (3, 15), "po_cilju": (3, 15), "po_ip_ukupno": (10, 15)},
    # Zahtjevi za pristup: 3 s iste IP adrese za isti grob i 20 po grobu u 24 sata (P-24).
    "zahtjev": {"po_ip": (3, 24 * 60), "po_cilju": (20, 24 * 60)},
    # Poruke u knjizi sjećanja (P-33): ovdje se broji svaka poslana poruka, ne neuspjeh.
    # S jedne IP adrese najviše 5 na sat (za sve grobove zajedno), za jedan grob 30 na sat.
    "poruka": {"po_ip": (5, 60), "po_cilju": (30, 60), "po_ip_ukupno": (5, 60)},
    # Prijave sadržaja (P-34): iste granice kao za poruke.
    "prijava_sadrzaja": {"po_ip": (5, 60), "po_cilju": (30, 60), "po_ip_ukupno": (5, 60)},
    # Prijava u /admin/ (sigurnosni pregled, S-2): 5 pogrešnih s iste IP adrese za isto ime
    # u 15 minuta, 10 s iste adrese za bilo koja imena, 20 za isto ime s bilo koje adrese u sat.
    "admin": {"po_ip": (5, 15), "po_cilju": (20, 60), "po_ip_ukupno": (10, 15)},
    # Gumbi na /demo/ (demo_ulaz): broji se svaki ulaz. S jedne IP adrese 10 u 15 minuta
    # (za oba demo računa zajedno), a u jedan demo račun najviše 300 ulaza na sat.
    "demo_ulaz": {"po_ip": (10, 15), "po_cilju": (300, 60), "po_ip_ukupno": (10, 15)},
    # Korak 2 aktivacije (S-6): broji se svako slanje, 10 s iste IP adrese i 20 za istu pločicu u sat.
    "aktivacija_korak2": {"po_ip": (10, 60), "po_cilju": (20, 60)},
}

# Na hostingu je aplikacija iza posrednika (proxyja), pa se IP adresa posjetitelja
# čita iz zaglavlja X-Forwarded-For. Lokalno mora ostati False.
IZA_PROXYJA = env.bool("IZA_PROXYJA", default=False)
# Koliko posrednika stoji ispred aplikacije (svaki dopisuje jednu adresu na kraj
# zaglavlja). Provjerava se pri objavi (P-42).
PROXY_BROJ_POSREDNIKA = env.int("PROXY_BROJ_POSREDNIKA", default=1)


# Produkcija (P-41). Zadane vrijednosti slijede DEBUG: lokalno (DEBUG=True) sve ostaje
# kao dosad, a bez DEBUG-a (hosting) vrijede sigurne vrijednosti i kad varijabla nije upisana.

# Adrese s kojih se smiju slati forme, s https:// (npr. https://vjecnaspomen.onrender.com).
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
if RENDER_EXTERNAL_HOSTNAME and f"https://{RENDER_EXTERNAL_HOSTNAME}" not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_EXTERNAL_HOSTNAME}")
if IZA_PROXYJA:
    # Proxy hostinga prima HTTPS i javlja to ovim zaglavljem. Bez proxyja zaglavlje
    # može poslati bilo tko, pa mu se tada ne vjeruje.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=not DEBUG)
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=not DEBUG)
# HSTS: počinjemo sa sat vremena; kad sve radi preko HTTPS-a, povećati (npr. 31536000).
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0 if DEBUG else 3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=not DEBUG)
# Preload tek s vlastitom domenom i HSTS-om od godinu dana (security.W021, README).
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)
if "test" in sys.argv[1:2]:
    # Testni klijent šalje zahtjeve preko HTTP-a; CI ih pokreće s DEBUG=False.
    SECURE_SSL_REDIRECT = False

# Greške 500 ispisuju se u izlaz (hosting ih sprema), bez tokena iz adrese
# (config/dnevnik.py). Lokalno ih već ispisuje runserver.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "bez_tokena": {"()": "config.dnevnik.BezTokena"},
        "samo_produkcija": {"()": "django.utils.log.RequireDebugFalse"},
    },
    "handlers": {
        "greske_u_izlaz": {
            "class": "logging.StreamHandler",
            "level": "ERROR",
            "filters": ["samo_produkcija", "bez_tokena"],
        },
    },
    "loggers": {
        "django.request": {"handlers": ["greske_u_izlaz"], "level": "ERROR"},
    },
}
# Ulazi administratora u tuđi grob (P-35) i izvozi (P-36) idu u izlaz i lokalno,
# kroz isti filtar. U testovima se ne ispisuju.
LOGGING["handlers"]["zapisi_u_izlaz"] = {
    "class": "logging.StreamHandler" if "test" not in sys.argv[1:2] else "logging.NullHandler",
    "level": "INFO",
    "filters": ["bez_tokena"],
}
for _zapisnik in ("vlasnik.dozvole", "jezgra.izvoz"):
    LOGGING["loggers"][_zapisnik] = {"handlers": ["zapisi_u_izlaz"], "level": "INFO", "propagate": False}
# Neposlani e-mailovi na rezerviranim domenama (P-42, config/posta.py): samo domena i broj.
LOGGING["loggers"]["config.posta"] = {"handlers": ["zapisi_u_izlaz"], "level": "INFO", "propagate": False}


# QR kodovi: početak linka na pločici, VELIKIM slovima (odluka 18).
# Lokalno IP adresa računala u kućnoj mreži, da mobitel može otvoriti kod.

QR_BAZNI_URL = env("QR_BAZNI_URL", default="HTTP://LOCALHOST:8000/G/").upper()
# Na Renderu bez upisane vrijednosti: adresa servisa (P-42). Prije ispisa pravih pločica
# s vlastitom domenom QR_BAZNI_URL treba upisati, jer se link na pločici više ne mijenja.
if RENDER_EXTERNAL_HOSTNAME and not env("QR_BAZNI_URL", default=""):
    QR_BAZNI_URL = f"HTTPS://{RENDER_EXTERNAL_HOSTNAME}/G/".upper()


# Prijava vlasnika linkom na e-mail (odluka 3, P-17)

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",  # admin (korisničko ime i lozinka)
    "sesame.backends.ModelBackend",  # link iz e-maila
]
SESAME_MAX_AGE = 15 * 60  # link vrijedi 15 minuta
SESAME_ONE_TIME = True  # i samo jednom
SESAME_TOKENS = ["sesame.tokens_v2"]
LOGIN_URL = "vlasnik:prijava"
# Prijava linkom traje 30 dana. Prijava u admin lozinkom ostaje na Djangovih 14 dana.
VLASNIK_PRIJAVA_SEKUNDI = 30 * 24 * 3600


# E-mail. Bez EMAIL_HOST u .env poruke se samo ispisuju u terminal (lokalni razvoj),
# a s njim se šalju preko SMTP poslužitelja (hosting, P-42). Poruke na rezervirane
# domene (@example.com, .test, .invalid…) tada se ne šalju, nego samo bilježe (config/posta.py).

DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Vječna spomen <noreply@localhost>")
# Kamo stižu prijave sadržaja (gumb „Prijavi”, P-34). Bez adrese prijava ostaje samo u adminu.
PRIJAVE_EMAIL = env("PRIJAVE_EMAIL", default="")

if env("EMAIL_HOST", default=""):
    MAILERS = {
        "default": {
            "BACKEND": "config.posta.SmtpBezRezerviranihDomena",
            "OPTIONS": {
                "host": env("EMAIL_HOST"),
                "port": env.int("EMAIL_PORT", default=587),
                "username": env("EMAIL_HOST_USER", default=""),
                "password": env("EMAIL_HOST_PASSWORD", default=""),
                "use_tls": env.bool("EMAIL_USE_TLS", default=True),
                "timeout": 20,
            },
        },
    }
else:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.console.EmailBackend",
        },
    }


# Javni demo (demo_ulaz): stranica /demo/ s lozinkom demo groba i gumbima za ulaz kao
# demo vlasnik ili demo partner, bez e-maila. Uključuje se samo na demo poslužitelju.
# Kad je False, /demo/ ne postoji (404), a dnevno vraćanje demoa ne radi ništa.
DEMO_ULAZ = env.bool("DEMO_ULAZ", default=False)
if "test" in sys.argv[1:2]:
    DEMO_ULAZ = False  # testovi ga uključuju sami (override_settings), neovisno o .env
# Koliko traje prijava kroz demo ulaz (ne 30 dana kao prijava linkom).
DEMO_PRIJAVA_SEKUNDI = 2 * 3600
