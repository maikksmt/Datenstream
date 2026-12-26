# syntax=docker/dockerfile:1
# Ziele: backend-dev, backend (Produktion), frontend-dev, proxy (Caddy mit Frontend und Static),
# stage (interne Videoansicht), runner (Browser und Encoder), rtmp-sink (lokales Testziel)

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
