# Teststrategie

## Starter-Kit (jetzt vorhanden)

```bash
python3 scripts/validate_starter_kit.py
python3 -m unittest discover -s tests/starter_kit -v
```

Der Validator kontrolliert Manifestdateien, lokale Markdown-Dateilinks, JSON,
einfache Frontmatter-Konventionen und Skill-Verweise. Er ist **kein vollständiger
Claude-Code-Schema-Validator** und führt keine Webanwendung aus. Die Selbsttests
prüfen auch absichtlich kaputte Eingaben und die sichere Übernahmehilfe.

## Anwendung (während M1–M7 implementieren)

Backend: pytest/pytest-django; echte PostgreSQL/PostGIS-Testdatenbank in CI, keine
SQLite-Ersatzabnahme für räumliche Modelle oder PostgreSQL-Constraints. HTTPX-
Transport mocken; normale Tests blockieren ausgehendes Netz. Fixe Zeit und lokale
Fixtures. Smoke-Tests gegen PEGELONLINE nur opt-in, wenige Requests, nicht in jedem PR.

Frontend: TypeScript-Check, Lint, Vitest und Playwright. Mockdaten eindeutig als
Demo, konsistente OpenAPI-Typen. Browserprüfung auch gegen tatsächliche Backend-
Fixtures im E2E-Test. Console Errors und failed network requests auswerten.

| Testgruppe | Pflichtfälle |
| --- | --- |
| Import | identisch wiederholt, korrigiert, verspätet, parallel, ungültig, teilerfolgreich |
| Historie | Zwischenwerte nachladen, Cursor nicht mit latest verwechseln, Überlappung, Quellfenster überschritten |
| Zeit | UTC, Sommer-/Winterzeit, Offset, zukünftige Werte, unbekanntes Intervall |
| Fachlogik | fehlende Referenzen, negative gültige Pegel, keine warnstufenähnliche Falschaussage |
| Kennzahlen | 24h-Basis fehlt, Toleranzrand, Lücken, keine Prozentwerte relativer Wasserstände |
| API | anonyme Writes verboten, Limits, Pagination, Filter, Fehlerform, Schema |
| UI | fresh/stale/unknown/error/offline/demo, fehlende Karte, kein Overflow |
| Betrieb | Migration einmalig, Worker-/Beat-Wiederanlauf, Cacheverlust, Backup/Restore |

## Auszuführende Qualitätsgates

In der Implementierung tatsächliche ausführbare Befehle/Make-Targets ergänzen:
Ruff, pytest, `manage.py check`, `makemigrations --check --dry-run`, Migrationen
auf leerer DB, OpenAPI-Generierung/Validierung, TS-Check, Vitest, Frontend-Build,
Playwright und Compose-Konfiguration. Produktionschecks mit Produktionssettings
und sicheren Testgeheimnissen, nicht mit lokalen Settings schönprüfen.

CI darf keine leeren Testsuiten als Produkterfolg ausgeben. Kit-CI separat
behalten, um bestehende Anweisungen nicht unbemerkt zu beschädigen. Coverage ist
Diagnose; neue Import-/Kennzahlenlogik benötigt aussagekräftige Randfalltests,
nicht nur eine künstlich erfüllte Prozentzahl.

## Last und Dauerbetrieb

Testdatengröße und Hardware dokumentieren. Snapshot-Latenz und Queryzahl messen;
N+1 vermeiden. Datenmenge hoch genug für realistische Indexprüfung, aber keine
unbelegten Hochlastversprechen. 24h-Soak-Test beobachtet Speicher, Jobs, Logs,
Browserzustand, Reconnect, Datenalter und Datensatzwachstum. Beginn/Ende und
Unterbrechungen protokollieren; begrenzte Agentensitzungen nicht als 24h-Test ausgeben.
