#!/bin/sh
# Spielt eine Sicherung in eine NEUE Datenbank ein. Die laufende bleibt unberührt.
# Aufruf: scripts/restore.sh DATEI [NEUER_DATENBANKNAME]
# Produktion: COMPOSE_FILE=compose.yaml:compose.production.yaml scripts/restore.sh …
set -eu
cd "$(dirname "$0")/.."
[ $# -ge 1 ] && [ -s "$1" ] || { echo "Aufruf: scripts/restore.sh DATEI [NEUER_NAME]" >&2; exit 2; }
file=$1
name=${2:-restore_$(date -u +%Y%m%d_%H%M%S)}
case $name in
    *[!a-z0-9_]* | [0-9]*) echo "Name nur aus a-z, 0-9 und _, ohne Ziffer am Anfang." >&2; exit 2 ;;
esac

db() { docker compose exec -T db sh -c "$1" sh "$name"; }

# createdb scheitert, falls der Name schon vergeben ist; es wird nie überschrieben.
db 'createdb -U "$POSTGRES_USER" -T template0 "$1"'
db 'pg_restore -U "$POSTGRES_USER" -d "$1" --no-owner --exit-on-error' < "$file"
echo "Wiederhergestellt in Datenbank: $name"
db 'psql -U "$POSTGRES_USER" -d "$1" -c "ANALYZE" -c "SELECT (SELECT count(*) FROM hydrology_station) AS stationen, (SELECT count(*) FROM hydrology_measurement) AS messwerte, (SELECT max(measured_at) FROM hydrology_measurement) AS neueste_messung"'
cat <<TEXT
Zum Umschalten nach Prüfung in .env setzen: POSTGRES_DB=$name
und die Dienste mit demselben Compose-Aufruf neu starten (up -d).
TEXT
