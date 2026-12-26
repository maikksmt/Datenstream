---
name: dashboard-design
description: Datenstream-Dashboards mit React, MapLibre und ECharts bauen; für Karten, Diagramme, Streamlayout, Datenzustände und visuelle Prüfungen.
---
# Dashboard-Workflow

Lies AGENTS.md, bestehende Komponenten/Typen und
[Dashboard-Spezifikation](../../../docs/DASHBOARD_SPECIFICATION.md).
Prüfe offizielle APIs der installierten React-/MapLibre-/ECharts-Versionen.

1. 1920x1080-Komposition mit klarer Blickhierarchie umsetzen.
2. Eigene API nutzen, nicht PEGELONLINE aus dem Browser anfragen.
3. Live/initial/empty/stale/error/offline/demo als ausdrückliche Zustände modellieren.
4. Karten-/Chartinstanzen wiederverwenden, Timer/Requests sauber beenden.
5. Lokal freigegebene Geometrien und sichtbare Attribution verwenden.
6. Zahlen, Einheiten, Quelle und tatsächliche Messzeit gut lesbar platzieren.
7. Fokusrotation ohne erforderliche Interaktion; keine übermäßigen Kamerafahrten.
8. Typecheck, Tests, Build und Playwright-Screenshots durchführen und ansehen.

Farben immer mit Text/Symbolen ergänzen. Kurvenlücken nicht verschleiern.
Keine frei erfundenen Geoformen als Deutschland, keine ungekennzeichneten Demo-
Werte oder ungesicherte Gefahrenbehauptungen. Interpolierte Flächen nicht aus
wenigen Pegeln als flächendeckende Messung präsentieren.

Abnahme: kein Overflow/Console Error; Quellen/Freshness sichtbar; Fehlerzustände
getestet. Ohne Browserzugriff Tests nicht als visuell verifiziert ausgeben.
