# syntax=docker/dockerfile:1
# Ziele: backend-dev, backend (Produktion), frontend-dev, proxy (Caddy mit Frontend und Static),
# database (PostgreSQL mit PostGIS), backup (Sicherungen), stage (interne Videoansicht), runner (Browser und Encoder), rtmp-sink (lokales Testziel)

# postgis/postgis gibt es nur für amd64. Dieses Image läuft nativ auf amd64 und arm64 und
# verwendet dieselbe PostgreSQL-Hauptversion, Distribution und PostGIS-Fassung wie zuvor;
# vorhandene Datenvolumes bleiben verwendbar.
FROM postgres:17-trixie@sha256:00bac32e99d4924150fa2a55aa5ae7ef0cea493b04f9484af55219ca20152a57 AS database
ARG POSTGIS_VERSION=3.7.0+dfsg-3.pgdg13+1
# Das Archiv behält jede Fassung, damit der Build auch später dasselbe Ergebnis liefert.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && sed 's|https\?://apt.postgresql.org/pub/repos/apt|https://apt-archive.postgresql.org/pub/repos/apt|; s|trixie-pgdg|trixie-pgdg-archive|' \
        /etc/apt/sources.list.d/pgdg.list > /etc/apt/sources.list.d/pgdg-archive.list \
    && apt-get update --error-on=any \
    && apt-get install -y --no-install-recommends \
        "postgresql-17-postgis-3=$POSTGIS_VERSION" "postgresql-17-postgis-3-scripts=$POSTGIS_VERSION" \
    && rm -rf /var/lib/apt/lists/*
COPY infrastructure/initdb-postgis.sql /docker-entrypoint-initdb.d/10-postgis.sql

FROM python:3.13.18-slim-trixie AS python-base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# GeoDjango benötigt GEOS, GDAL und PROJ als Systembibliotheken.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgdal36 libgeos-c1t64 libproj25 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv==0.14.0 \
    && useradd --uid 10001 --create-home app
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./

FROM python-base AS backend-dev
RUN uv sync --locked --no-cache
COPY backend/ ./
USER app
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

FROM python-base AS backend
RUN uv sync --locked --no-dev --no-cache
COPY backend/ ./
# Nur Platzhalter für diesen Build-Schritt; sie landen nicht in der Image-Konfiguration.
RUN DJANGO_SETTINGS_MODULE=config.settings.local DJANGO_SECRET_KEY=build-only \
    DJANGO_ALLOWED_HOSTS=localhost POSTGRES_DB=x POSTGRES_USER=x POSTGRES_PASSWORD=x \
    python manage.py collectstatic --noinput
USER app
CMD ["gunicorn", "config.wsgi:application", "--config", "gunicorn.conf.py"]

# Wie backend, zusätzlich mit den Werkzeugen für Archiv, externe Kopie und Restore-Probe.
FROM backend AS backup
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates postgresql-client-17 restic \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o app -g app -m 700 /backups
USER app
CMD ["python", "manage.py", "run_backups"]

FROM node:26.15.1-trixie-slim AS frontend-dev
# Vite schreibt beim Start temporäre Dateien neben seine Konfiguration.
RUN install -d -o node -g node /app
WORKDIR /app
USER node
COPY --chown=node:node frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY --chown=node:node frontend/ ./
CMD ["npm", "run", "dev"]

FROM frontend-dev AS frontend-build
RUN npm run build

# Nur im internen Netz: Videoansicht für den Runner, ohne Zugriff auf Steuerung oder Admin.
FROM caddy:2.11.9-alpine AS stage
COPY infrastructure/Caddyfile.stage /etc/caddy/Caddyfile
COPY --from=frontend-build /app/dist /srv/frontend

# Browser, virtueller Bildschirm und Encoder; der Runner selbst nutzt nur die Standardbibliothek.
FROM python:3.13.18-slim-trixie AS runner
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LANG=C.UTF-8
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates chromium ffmpeg fonts-dejavu-core fonts-liberation2 xvfb \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home app \
    && install -d -o app -g app /recordings
WORKDIR /app
# Kein Übersetzungs-, Anmelde- oder Hinweisfenster darf im Videobild erscheinen.
COPY infrastructure/chromium-policy.json /etc/chromium/policies/managed/datenstream.json
COPY runner/datenstream_runner ./datenstream_runner
USER app
CMD ["python", "-m", "datenstream_runner"]

# Empfängt und speichert lokale Tests. Kein Ziel außerhalb des eigenen Rechners.
FROM bluenviron/mediamtx:1.23.0@sha256:f4834aaaae8fc4ddd120c19e2355d970a3d261202a9050c4fa69e56c55ef8b4a AS mediamtx
FROM caddy:2.11.9-alpine AS rtmp-sink
RUN adduser -D -H -u 10001 app && install -d -o app -g app /recordings
COPY --from=mediamtx /mediamtx /usr/local/bin/mediamtx
COPY infrastructure/mediamtx.yml /etc/mediamtx.yml
USER app
ENTRYPOINT []
CMD ["mediamtx", "/etc/mediamtx.yml"]

FROM caddy:2.11.9-alpine AS proxy
COPY infrastructure/Caddyfile /etc/caddy/Caddyfile
COPY --from=frontend-build /app/dist /srv/frontend
COPY --from=backend /app/staticfiles /srv/static
