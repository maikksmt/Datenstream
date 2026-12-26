#!/bin/sh
# Erzeugt die lokale Kartengrundlage aus BKG VG2500 (dl-de/by-2-0).
# Nur bei Aktualisierung der Geometrie nötig; benötigt curl, unzip, sha256sum und Node.
# Aufruf: scripts/build_basemap.sh
set -eu
cd "$(dirname "$0")/.."
url=https://daten.gdz.bkg.bund.de/produkte/vg/vg2500/aktuell/vg2500_12-31.utm32s.shape.zip
expected=2782060b2e518fc60cce2f8b1201334cd783d3225e6c7552655aa0b33b056d05
out=$PWD/frontend/public/geo
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

curl -fsSL "$url" -o "$work/vg2500.zip"
actual=$(sha256sum "$work/vg2500.zip" | cut -d' ' -f1)
if [ "$actual" != "$expected" ]; then
    echo "Prüfsumme weicht ab ($actual). Neuen Datenstand und Lizenz prüfen, dann hier und in" >&2
    echo "THIRD_PARTY_NOTICES.md eintragen." >&2
    exit 1
fi
unzip -q "$work/vg2500.zip" 'vg2500/VG2500_LAN.*' -d "$work"
# GF 9 = Landfläche; topologisch vereinfacht, damit Ländergrenzen lückenlos bleiben.
npx --yes mapshaper@0.8.32 "$work/vg2500/VG2500_LAN.shp" \
    -filter 'GF==9' -dissolve GEN -proj wgs84 -simplify weighted 45% keep-shapes \
    -each 'name=GEN' -filter-fields name \
    -o "$out/laender.json" format=geojson precision=0.0001 \
    -lines -each 'kind=TYPE' -filter-fields kind \
    -o "$out/grenzen.json" format=geojson precision=0.0001
ls -l "$out"
