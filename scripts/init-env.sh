#!/bin/sh
# Erzeugt eine Umgebungsdatei mit zufälligen Secrets aus einer Vorlage.
# Aufruf: scripts/init-env.sh [ZIEL] [VORLAGE]. Vorhandene Werte bleiben immer erhalten;
# einer älteren Datei werden nur später hinzugekommene Secrets angefügt.
set -eu
cd "$(dirname "$0")/.."
target=${1:-.env}
template=${2:-.env.example}

random() { LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c "$1"; }
# Fernet-Schlüssel: 32 zufällige Bytes, URL-sicher in Base64.
fernet() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '\n'; }

umask 077
if [ -e "$target" ]; then
    added=
    for name in RUNNER_TOKEN CREDENTIALS_KEYS RESTIC_PASSWORD; do
        grep -q "^$name=" "$target" && continue
        [ "$name" = CREDENTIALS_KEYS ] && value=$(fernet) || value=$(random 48)
        # Eine fehlende letzte Zeilenschaltung darf keinen vorhandenen Wert verlängern.
        [ -z "$(tail -c 1 "$target")" ] || echo >> "$target"
        printf '%s=%s\n' "$name" "$value" >> "$target"
        added="$added $name"
    done
    [ -z "$added" ] && echo "$target existiert bereits und bleibt unverändert." ||
        echo "$target ergänzt um:$added. Bitte die Datei erneut sichern."
    exit 0
fi

tmp="$target.tmp.$$"
trap 'rm -f "$tmp"' EXIT
secret=$(random 64)
password=$(random 32)
runner=$(random 48)
backup=$(random 48)
credentials=$(fernet)
[ "${#secret}" -eq 64 ] && [ "${#password}" -eq 32 ] &&
    [ "${#runner}" -eq 48 ] && [ "${#backup}" -eq 48 ] && [ "${#credentials}" -eq 44 ] || { echo "Zufallswerte konnten nicht erzeugt werden." >&2; exit 1; }
sed -e "s/^DJANGO_SECRET_KEY=\$/DJANGO_SECRET_KEY=$secret/" \
    -e "s/^POSTGRES_PASSWORD=\$/POSTGRES_PASSWORD=$password/" \
    -e "s/^RESTIC_PASSWORD=\$/RESTIC_PASSWORD=$backup/" \
    -e "s/^RUNNER_TOKEN=\$/RUNNER_TOKEN=$runner/" \
    -e "s/^CREDENTIALS_KEYS=\$/CREDENTIALS_KEYS=$credentials/" "$template" > "$tmp"
mv "$tmp" "$target"
echo "$target mit zufälligen Secrets erzeugt (nur für Sie lesbar, nicht committen)."
