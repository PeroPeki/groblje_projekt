# Docker slika aplikacije (P-41). Gradnja: docker build -t vjecnaspomen .
# Ista verzija Pythona kao u CI-ju (.github/workflows/testovi.yml).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg za obradu videa (P-30).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Prvo samo requirements.txt: dok se on ne promijeni, Docker ponovno koristi ovaj sloj.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# CSS i statičke datoteke nastaju pri gradnji. SECRET_KEY i baza ovdje postoje samo
# dok se slika gradi i nisu tajna; prave vrijednosti dolaze iz postavki hostinga.
# Tailwind program (verzija iz TAILWIND_CLI_VERSION) preuzima se i nakon gradnje briše.
RUN export SECRET_KEY=samo-za-gradnju-slike \
        DATABASE_URL=sqlite:////tmp/gradnja.sqlite3 \
        ALLOWED_HOSTS=localhost \
        DEBUG=False \
    && python manage.py tailwind build \
    && python manage.py collectstatic --noinput \
    && rm -rf .django_tailwind_cli /tmp/gradnja.sqlite3 /tmp/.django-tailwind-cli

# Aplikacija ne radi kao root. Kod ostaje u vlasništvu roota, pa ga proces ne može mijenjati.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin aplikacija
USER aplikacija

ENV PORT=8000
EXPOSE 8000
CMD ["./pokreni.sh"]
