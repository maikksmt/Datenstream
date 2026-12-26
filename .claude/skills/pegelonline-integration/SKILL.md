---
name: pegelonline-integration
description: PEGELONLINE-Adapter und Hydrologieimporte bearbeiten; für Stationssync, Current-Werte, Backfill, Historienabgleich, Referenzen und Importfehler.
---
# PEGELONLINE-Workflow

Lies AGENTS.md, den vorhandenen Adapter/Importservice und
[PEGELONLINE-Vertrag](../../../docs/PEGELONLINE.md).
Offizielle Referenz vor jeder Änderung prüfen:
https://pegelonline.wsv.de/webservice/dokuRestapi

## Umsetzung

- Katalog, aktuelle Werte und historische Zeitfenster getrennt behandeln.
- Sammelabfragen bevorzugen; Timeout, globales Budget, Cacheheader und Backoff.
- Queryparameter sicher encodieren, TLS nicht abschalten.
- Daten zuerst validieren, dann in kurzen DB-Transaktionen speichern.
- Unique pro Zeitreihe/Messzeit; Korrekturen revisionsfähig übernehmen.
- latest_observed_at niemals als Vollständigkeitscursor nutzen.
- Nachlieferungen mit Überlappungsfenstern, stabilem Cursor und Wiederanlauf behandeln.
- Herkunft, Messzeit, Einheit, Referenzgültigkeit und Quellstatus bewahren.
- Eigene Frischebewertung von Quellstatus und hydrologischer Klassifikation trennen.

## Fachliche Verbote

Keine fehlenden Messwerte erfinden. Keine beliebig lange API-Historie versprechen.
MHW/HSW sind keine amtlichen Warnstufen. Absolute Pegelstände nicht deutschlandweit
als Gefahr vergleichen. Tide und unbekannte Zuordnung nicht unterschlagen.

## Prüfung

Wiederholungen, Korrekturen, Zeitlücken, ungültige Zeitzonen, negative Werte,
Teilantworten, Null-/Unknown-Status, Parallelität und Retry-Limits testen.
Normale Tests lokal; kleine echte Quellenprobe nur opt-in. Bericht nennt Quelle,
Annahmen, konkrete Tests und offene Unsicherheiten.
