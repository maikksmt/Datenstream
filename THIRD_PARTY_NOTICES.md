# Hinweise zu Inhalten Dritter

## Kartengeometrie

| Feld | Angabe |
| --- | --- |
| Dateien | `frontend/public/geo/laender.json`, `frontend/public/geo/grenzen.json` |
| Datensatz | Verwaltungsgebiete 1:2 500 000 (VG2500), Stand 31.12.2025 |
| Anbieter | Bundesamt für Kartographie und Geodäsie (BKG) |
| Lizenz | [Datenlizenz Deutschland, Namensnennung, Version 2.0](https://www.govdata.de/dl-de/by-2-0) |
| Quellenvermerk | © [BKG](https://www.bkg.bund.de) (2026) dl-de/by-2-0, Daten verändert, [Datenquellen](https://sgx.geodatenzentrum.de/web_public/gdz/datenquellen/datenquellen_vg_nuts.pdf) |
| SHA-256 des Archivs | `2782060b2e518fc60cce2f8b1201334cd783d3225e6c7552655aa0b33b056d05` |
| Bearbeitung | Landflächen ausgewählt, nach Ländern zusammengefasst, nach WGS84 umgerechnet, mit mapshaper 0.8.32 auf 45 % der Punkte vereinfacht, auf 4 Nachkommastellen gerundet |
| Wiederholbar mit | `scripts/build_basemap.sh` |

Der Quellenvermerk steht in jeder Dashboard-Ansicht in der Fußzeile und darf nicht
ausgeblendet werden.

## Messdaten

Wasserstraßen- und Schifffahrtsverwaltung des Bundes (WSV), PEGELONLINE. Lizenz laut
[Nutzungsbedingungen](https://pegelonline.wsv.de/gast/nutzungsbedingungen) (Stand
21.05.2024): DL-DE-Zero-2.0. Im Repository liegen keine echten Messwerte.

## Schriften und Symbole

Keine fremden Dateien. Die Oberfläche nutzt Systemschriften; Kartensymbole und Favicon
sind eigene Zeichnungen im Code.

## Softwarepakete

Direkte Laufzeitabhängigkeiten des ausgelieferten Frontends: React (MIT), MapLibre GL JS
(BSD-3-Clause), Apache ECharts (Apache-2.0). Die vollständigen Listen stehen in
`backend/uv.lock` und `frontend/package-lock.json`. Redis 8 steht wahlweise unter
RSALv2, SSPLv1 oder AGPLv3 und läuft als unverändertes Container-Image. Als eigenständige
Programme laufen außerdem Chromium (BSD-3-Clause und weitere), FFmpeg mit x264 (GPL-2.0-or-later
in der Debian-Fassung), PostGIS (GPL-2.0-or-later), restic (BSD-2-Clause), MediaMTX (MIT) und
Caddy (Apache-2.0). Vor einer
Weitergabe fertiger Images an Dritte sind die Lizenztexte aller Pakete beizulegen.
