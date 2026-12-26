# Kurzbefehle für den lokalen Betrieb. `make help` zeigt alle Ziele.
COMPOSE = docker compose -f compose.yaml -f compose.local.yaml $(COMPOSE_EXTRA)
DEMO = LOCAL_HTTP_PORT=8081 LOCAL_API_PORT=8001 docker compose -p datenstream-demo \
	-f compose.yaml -f compose.local.yaml -f compose.demo.yaml $(COMPOSE_EXTRA)
MANAGE = $(COMPOSE) run --rm --no-deps web python manage.py

.DEFAULT_GOAL := help
.PHONY: help init build up bootstrap down logs ps migrate superuser check-data \
	demo-up demo-down test lint frontend-test e2e api-types kit-check

help: ## Diese Übersicht
	@grep -hE '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | expand -t 16

init: ## .env mit zufälligen lokalen Secrets erzeugen (überschreibt nichts)
	@scripts/init-env.sh

build: init ## Images bauen
	$(COMPOSE) build

up: init ## Alle Dienste starten; Migrationen laufen dabei genau einmal
	$(COMPOSE) up -d --build --wait --wait-timeout 180

bootstrap: init ## Erststart: Katalog, aktuelle Werte und Fokus-Historie, danach alle Dienste
	scripts/bootstrap.sh $(COMPOSE)

down: ## Stoppen; Datenvolumes bleiben erhalten
	$(COMPOSE) down

logs: ## Protokolle verfolgen
	$(COMPOSE) logs -f --tail=100

ps: ## Zustand der Dienste
	$(COMPOSE) ps

migrate: ## Migrationen anwenden
	$(MANAGE) migrate --noinput

superuser: ## Admin-Konto interaktiv anlegen
	$(MANAGE) createsuperuser

check-data: ## Datenalter und Importzustand prüfen
	$(MANAGE) check_data_freshness

demo-up: init ## Demo mit fiktiven Daten auf http://localhost:8081 (getrenntes Volume)
	$(DEMO) up -d --build --wait --wait-timeout 180 frontend

demo-down: ## Demo stoppen
	$(DEMO) down

test: init ## Backendtests gegen PostgreSQL/PostGIS
	$(COMPOSE) up -d --wait db
	$(COMPOSE) run --rm --no-deps -T -e DJANGO_SETTINGS_MODULE=config.settings.test web \
		pytest -p no:cacheprovider

lint: init ## Ruff und Migrationsprüfung
	$(COMPOSE) up -d --wait db
	$(COMPOSE) run --rm --no-deps -T web sh -c \
		"ruff check --no-cache . && ruff format --no-cache --check . && python manage.py makemigrations --check --dry-run"

frontend-test: init ## Typen, Lint und Unit-Tests im Frontend (benötigt Node auf dem Host)
	cd frontend && npm ci && npm run typecheck && npm run lint && npm run format:check && npm test

e2e: demo-up ## Browsertests gegen die Demo (benötigt Node und Playwright-Chromium auf dem Host)
	cd frontend && npm ci && E2E_BASE_URL=http://localhost:8081 npm run e2e

api-types: init ## OpenAPI-Datei und TypeScript-Typen neu erzeugen (benötigt Node auf dem Host)
	$(COMPOSE) run --rm --no-deps -T web python manage.py spectacular --validate --fail-on-warn > frontend/openapi.yaml
	cd frontend && npm run generate:api

kit-check: ## Prüfungen des Starter Kits
	python3 scripts/validate_starter_kit.py
	python3 -m unittest discover -s tests/starter_kit -v
