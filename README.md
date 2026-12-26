# Datenstream

Modulare Datenplattform für deutschlandweite, videooptimierte Live-Dashboards.
Erstes Modul: **Pegelmonitor** mit Wasserständen der Bundeswasserstraßen aus PEGELONLINE.

Die Anwendung holt Stationen, aktuelle Werte und Verläufe regelmäßig ab, speichert sie in
einer eigenen Datenbank und zeigt sie auf einer Deutschlandkarte. Eine Streamansicht in
1920 × 1080 läuft ohne Bedienung. Im geschützten **Control Center** unter `/control/` lassen
sich Streams einrichten, starten und überwachen; Browser und Encoder laufen auf dem Server,
ein eigener Rechner mit OBS ist nicht nötig.

**Kein Warnsystem.** Gezeigt werden ungeprüfte Rohdaten. MNW und MHW sind langjährige
Kennwerte, keine Hochwasserstufen. Welche Teile womit geprüft sind, steht in
[docs/PROGRESS.md](docs/PROGRESS.md).

## Schnellstart

Benötigt werden Git, Make und Docker mit Compose-Plugin (Linux, macOS oder Windows mit
WSL2). Konto und API-Schlüssel sind nicht nötig. Die Images laufen nativ
auf x86-64 und ARM64; auf einem Mac mit Apple Silicon ist der Ablauf noch nicht geprüft.

```bash
git clone https://github.com/maikksmt/Datenstream.git
cd Datenstream
make bootstrap
```

`make bootstrap` erzeugt eine lokale `.env` mit zufälligen Secrets, baut die Images,
legt die Datenbank an, lädt Stationen und aktuelle Werte und startet alle Dienste.
Danach öffnen:

- Übersicht: <http://localhost:8080/>
- Pegelmonitor: <http://localhost:8080/dashboards/pegel/>
- Streamansicht: <http://localhost:8080/dashboards/pegel/?mode=stream>
- Control Center: <http://localhost:8080/control/>
- API-Dokumentation: <http://localhost:8080/api/docs/>

Den Verlauf der übrigen Stationen lädt der Worker nach. Wegen des bewusst kleinen
Abrufbudgets dauert das etwa eine halbe Stunde; bis dahin steht „Historie im Aufbau“ im Bild.

## Tägliche Befehle

| Befehl | Zweck |
| --- | --- |
| `make up` / `make down` | starten / stoppen, Daten bleiben erhalten |
| `make ps` / `make logs` | Zustand / Protokolle |
| `make superuser` | Konto für <http://localhost:8080/admin/> anlegen |
| `make control-account NAME=anna ROLE=Administrator` | Konto fürs Control Center |
| `make check-data` | Datenalter und Importzustand |
| `make demo-up` / `make demo-down` | Demo mit fiktiven Daten auf <http://localhost:8081> |
| `make help` | alle Befehle |

Die Demo hat eine eigene Datenbank und ist im Bild deutlich gekennzeichnet. Der
Live-Betrieb fällt nie auf Demo-Daten zurück.

## Tests

```bash
make lint            # Ruff und fehlende Migrationen
make test            # Backend gegen PostgreSQL/PostGIS
make frontend-test   # Typen, Lint, Format und Unit-Tests (Node auf dem Host)
make e2e             # Browsertests gegen die Demo (Node und Playwright-Chromium)
make runner-test     # Browser-/Encoder-Steuerung (nur Python)
make scripts-test    # Betriebsskripte (nur Python)
make stream-smoke    # zwei echte Streams gegen das lokale Testziel
make kit-check       # Prüfungen des Starter Kits
```

Kein Test ruft PEGELONLINE ab. Die getrennte Live-Probe beschreibt
[docs/TESTING.md](docs/TESTING.md).

## Control Center auf dem iPhone

`https://DOMAIN/control/` in Safari öffnen, anmelden und über „Teilen → Zum Home-Bildschirm“
ablegen. Übersicht, Start, Stop, Vorschau und Störungen sind für die schmale Ansicht ausgelegt.
Rollen: *Viewer* sieht, *Operator* bedient Streams, *Administrator* verwaltet zusätzlich
YouTube, Aufbewahrung und Sicherungen.

## Auf dem Server

`compose.production.yaml` mit Caddy und HTTPS, Deployment mit `scripts/deploy.sh`. Lokal und in
CI geprüft, noch auf keinem Server ausgerollt:
[docs/DEPLOYMENT_UBUNTU.md](docs/DEPLOYMENT_UBUNTU.md). GitHub dient nur als Repository
und CI; GitHub Pages kann das Backend nicht betreiben.

## Orientierung

| Bereich | Einstieg |
| --- | --- |
| Ziele und Abnahme | [Anforderungen](docs/REQUIREMENTS.md), [Roadmap](docs/ROADMAP.md) |
| Architektur und Versionen | [Architektur](docs/ARCHITECTURE.md), [Technologien](docs/TECH_STACK.md), [Abhängigkeiten](docs/DEPENDENCY_REVIEW.md) |
| PEGELONLINE | [Schnittstelle](docs/PEGELONLINE.md), [Datenmodell](docs/DATA_MODEL.md) |
| API und Oberfläche | [API](docs/API_SPECIFICATION.md), [Dashboard](docs/DASHBOARD_SPECIFICATION.md), [Streaming](docs/STREAMING.md) |
| Betrieb | [Lokal](docs/LOCAL_DEVELOPMENT.md), [Ubuntu](docs/DEPLOYMENT_UBUNTU.md), [Betrieb](docs/OPERATIONS.md), [Aufbewahrung](docs/RETENTION.md), [Abnahme](docs/ACCEPTANCE.md) |
| Qualität und Sicherheit | [Tests](docs/TESTING.md), [Sicherheit](SECURITY.md) |
| Arbeit mit Claude Code | [Arbeitsablauf](docs/AGENT_WORKFLOW.md), [CLAUDE.md](CLAUDE.md), [iPhone-Anleitung](START-HIER-IPHONE.md), [INSTALL.md](INSTALL.md) |
| Herkunft und Rechte | [Quellen](docs/SOURCES.md), [Datenquellen](docs/DATA_SOURCES.md), [Lizenzstatus](docs/LICENSING.md), [Hinweise Dritter](THIRD_PARTY_NOTICES.md) |

## Rechte

Software: [Apache License 2.0](LICENSE), siehe [Lizenzstatus](docs/LICENSING.md).
Messdaten: WSV, PEGELONLINE, DL-DE-Zero-2.0. Karte: © BKG (2026) dl-de/by-2-0,
Daten verändert.
