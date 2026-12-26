#!/bin/sh
# Erststart, beliebig wiederholbar. Aufruf mit dem Compose-Befehl als Argumenten,
# üblicherweise über `make bootstrap`. Löscht keine Daten.
set -eu
[ $# -gt 0 ] || { echo "Aufruf: make bootstrap" >&2; exit 2; }

step() { printf '\n==> %s\n' "$1"; }

step "Images bauen, Datenbank und Redis starten, Migrationen ausführen"
"$@" up -d --build --wait --wait-timeout 180 web

step "Stationskatalog abrufen"
"$@" exec -T web python manage.py sync_pegelonline_stations

step "Aktuelle Wasserstände abrufen"
"$@" exec -T web python manage.py fetch_pegelonline_current

step "48 Stunden Historie der Fokusstationen laden"
"$@" exec -T web python manage.py backfill_pegelonline --hours 48 --focus

step "Worker, Beat und Oberfläche starten"
"$@" up -d --wait --wait-timeout 180

cat <<'TEXT'

Fertig: http://localhost:8080/dashboards/pegel/
Die Historie der übrigen Stationen lädt der Worker im Hintergrund nach. Wegen des
Abrufbudgets von höchstens 30 Anfragen je Minute dauert das etwa eine halbe Stunde.
TEXT
