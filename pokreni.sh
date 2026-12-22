#!/bin/sh
# Pokretanje u Docker slici (P-41): migracije, radni proces i web u istom servisu.
set -eu

python manage.py migrate --noinput

# Radni proces za slike i videe (django-q2). Za demo radi u istom servisu kao web,
# što štedi drugi servis na hostingu (README, „Produkcija”). Ako se sruši, petlja
# ga nakon 5 sekundi ponovno pokreće.
(
    while true; do
        python manage.py qcluster || true
        echo "qcluster je stao, ponovno pokretanje za 5 s" >&2
        sleep 5
    done
) &

# exec: gunicorn postaje glavni proces i prima signal za gašenje od hostinga.
# Port, broj radnika i zapis zahtjeva su u gunicorn.conf.py.
exec gunicorn config.wsgi
