#!/bin/sh
set -e
python3 backend/manage.py migrate --noinput
python3 backend/manage.py seed_default_admin
exec python3 -m gunicorn --chdir backend config.wsgi:application --bind "0.0.0.0:${PORT:-8080}" --workers 1 --threads 8 --timeout 120
