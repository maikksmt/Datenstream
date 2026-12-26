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

## Anwendung

| Befehl | Umfang |
| --- | --- |
| `make lint` | Ruff, Format, fehlende Migrationen |
| `make test` | pytest gegen echtes PostgreSQL/PostGIS, Netzwerkzugriffe gesperrt |
| `make frontend-test` | TypeScript, ESLint, Prettier, Vitest |
| `make e2e` | Playwright gegen die Demo; einmalig `cd frontend && npx playwright install chromium` |
| `make runner-test` | Runner ohne Browser und Encoder |
| `make scripts-test` | Auswertung des Dauerlaufs, SSH-Sperre |
| `make stream-smoke` | zwei echte Streams über Steuerung, Browser und Encoder, Prüfung der Aufnahme |
| `make api-types` | OpenAPI-Schema und TypeScript-Typen neu erzeugen |

`.github/workflows/application.yml` führt dieselben Befehle aus und baut und startet
zusätzlich den Produktions-Stack samt Sicherung und Wiederherstellung. Streaming und
Produktions-Stack laufen dort nativ auf x86-64 und ARM64. `make e2e` und `make stream-smoke`
legen in der Demo ein Konto mit zufälligem Passwort an.

**Live-Probe (nur bewusst, genau zwei Anfragen):**

```bash
docker compose -f compose.yaml -f compose.local.yaml run --rm \
  -e DJANGO_SETTINGS_MODULE=config.settings.test web pytest -p no:cacheprovider -m live
```

## Grundsätze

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

Vor jedem Pull Request ausführen: Ruff, pytest, `manage.py check`, `makemigrations --check --dry-run`, Migrationen
auf leerer DB, OpenAPI-Generierung/Validierung, TS-Check, Vitest, Frontend-Build,
Playwright und Compose-Konfiguration. Produktionschecks mit Produktionssettings
und sicheren Testgeheimnissen, nicht mit lokalen Settings schönprüfen.

CI darf keine leeren Testsuiten als Produkterfolg ausgeben. Kit-CI separat
behalten, um bestehende Anweisungen nicht unbemerkt zu beschädigen. Coverage ist
Diagnose; neue Import-/Kennzahlenlogik benötigt aussagekräftige Randfalltests,
nicht nur eine künstlich erfüllte Prozentzahl.

## Last und Dauerbetrieb

**Messung vom 2026-12-26:** 1.000 W-Reihen, 2,9 Millionen Messwerte (30 Tage, 515 MB),
4 Kerne Xeon 2,1 GHz, 15 GB RAM, alles in einer virtuellen Maschine, warmer
Datenbankcache, ein Client, 40 Wiederholungen. Vollständiger Aufbau des Snapshots ohne
Anwendungscache: Median 124 ms, p95 159 ms, 8 Abfragen (Ziel: p95 unter 500 ms).
24-Stunden-Verlauf p95 11 ms, Stationsliste p95 37 ms. Das ist kein Lasttest mit
mehreren Nutzern. Ein 24-Stunden-Lauf wurde **nicht** durchgeführt; Ablauf in
[DEPLOYMENT_UBUNTU.md](DEPLOYMENT_UBUNTU.md), Videomessungen in [STREAMING.md](STREAMING.md).

Testdatengröße und Hardware dokumentieren. Snapshot-Latenz und Queryzahl messen;
N+1 vermeiden. Datenmenge hoch genug für realistische Indexprüfung, aber keine
unbelegten Hochlastversprechen. 24h-Soak-Test beobachtet Speicher, Jobs, Logs,
Browserzustand, Reconnect, Datenalter und Datensatzwachstum. Beginn/Ende und
Unterbrechungen protokollieren; begrenzte Agentensitzungen nicht als 24h-Test ausgeben.
