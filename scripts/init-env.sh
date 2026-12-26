#!/bin/sh
# Erzeugt eine Umgebungsdatei mit zufälligen Secrets aus einer Vorlage.
# Aufruf: scripts/init-env.sh [ZIEL] [VORLAGE]; überschreibt nie eine vorhandene Datei.
set -eu
cd "$(dirname "$0")/.."
target=${1:-.env}
template=${2:-.env.example}

if [ -e "$target" ]; then
    echo "$target existiert bereits und bleibt unverändert."
    exit 0
fi

random() { LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c "$1"; }

umask 077
tmp="$target.tmp.$$"
trap 'rm -f "$tmp"' EXIT
secret=$(random 64)
password=$(random 32)
[ "${#secret}" -eq 64 ] && [ "${#password}" -eq 32 ] || { echo "Zufallswerte konnten nicht erzeugt werden." >&2; exit 1; }
sed -e "s/^DJANGO_SECRET_KEY=\$/DJANGO_SECRET_KEY=$secret/" \
    -e "s/^POSTGRES_PASSWORD=\$/POSTGRES_PASSWORD=$password/" "$template" > "$tmp"
mv "$tmp" "$target"
echo "$target mit zufälligen Secrets erzeugt (nur für Sie lesbar, nicht committen)."
