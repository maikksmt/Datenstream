# syntax=docker/dockerfile:1
# Ziele: backend-dev, backend (Produktion), frontend-dev, proxy (Caddy mit Frontend und Static)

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

FROM caddy:2.11.9-alpine AS proxy
COPY infrastructure/Caddyfile /etc/caddy/Caddyfile
COPY --from=frontend-build /app/dist /srv/frontend
COPY --from=backend /app/staticfiles /srv/static
