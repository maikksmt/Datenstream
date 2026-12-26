#!/bin/sh
# Sichert die Datenbank des laufenden Compose-Projekts und prüft das Archiv.
# Aufruf: scripts/backup.sh [ZIELORDNER]
# Produktion: COMPOSE_FILE=compose.yaml:compose.production.yaml scripts/backup.sh
set -eu
cd "$(dirname "$0")/.."
target=${1:-backups}
umask 077
mkdir -p "$target"
file="$target/datenstream-$(date -u +%Y%m%dT%H%M%SZ).dump"
partial="$file.partial"
trap 'rm -f "$partial"' EXIT

docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$partial"
# Ein lesbares Archiv ohne Messwerttabelle gilt nicht als Sicherung.
docker compose exec -T db pg_restore --list < "$partial" | grep -q 'TABLE DATA public hydrology_measurement ' || {
    echo "Sicherung ist unvollständig und wurde verworfen." >&2
    exit 1
}
mv "$partial" "$file"
echo "Gesichert: $file ($(wc -c < "$file") Byte)"
echo "Bitte verschlüsselt auf ein anderes System kopieren."
