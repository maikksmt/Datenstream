# Implementierungsroadmap

Tatsächlicher Stand je Meilenstein: [PROGRESS.md](PROGRESS.md).
Auftrag: [prompts/01-build-mvp.md](../prompts/01-build-mvp.md).

| Meilenstein | Ergebnis | Abnahme vor Abschluss |
| --- | --- | --- |
| M0 — Grundlage | Dieses Kit, Agenten, Specs, Kit-Prüfungen | Validator und Selbsttests |
| M1 — Laufzeitbasis | echte Django-/React-Projekte, Settings, Lockfiles, lokale Compose-Dienste | Build, DB-Migration, Health, leerer Browserzustand |
| M2 — Datenkern | Modelle, Admin, Constraints, Fixtures, Services | PostgreSQL/PostGIS-Tests, keine fehlenden Migrationen |
| M3 — PEGELONLINE | Katalog, aktuelle Werte, begrenzter Backfill, Reconciliation, Jobs | Idempotenz, Korrekturen, Ausfälle, opt-in echter Smoke-Test |
| M4 — API | versionierte lesende Endpunkte, Limits, OpenAPI, Snapshot | Rechte-/Schema-/Performanceprüfungen |
| M5 — Dashboard | Karte, Kennzahlen, Diagramme, Frische, Streamlayout | Browsertests und gesichtete Screenshots |
| M6 — Betrieb | separater Produktions-Compose, Proxy/TLS, Backups, Runbooks | Produktionssettings und Konfiguration prüfen; kein echter Deploy |
| M7 — Übergabe | CI für Anwendung, Quickstart, Betriebsnachweise, Review | frischer lokaler Start, ehrlicher Abschlussbericht |

| M8 — Fundament des Ausbaus | Aufträge, Lizenz, Abhängigkeiten, Profile und Konfiguration | Tests, Prüfbericht der Abhängigkeiten |
| M9 — Control Center | Rollen, API, Oberfläche für Desktop und iPhone, Kennzahlen | Rechte- und Browsertests |
| M10 — Videopipeline | Runner, Encoder, lokales Testziel, zwei parallele Streams | geprüfte Aufnahmen, Störungstests |
| M11 — YouTube | OAuth, Sendungen, Zeitpläne, Dauerbetrieb | Simulator; echter privater Test nach Freigabe |
| M12 — Betrieb | Aufbewahrung, externe Sicherung, Meldungen, Deployment, Dauerlauf | Produktions-Stack, Restore-Probe |
| M13 — Oracle | Bestandsaufnahme, Deployment, Abnahme auf dem Server | [ACCEPTANCE.md](ACCEPTANCE.md) |

## Reihenfolge und Schnitt

Früh einen vertikalen Pfad fertigstellen: Fixture -> DB -> API -> Browser.
Danach den produktiven Import verbinden. Kleine committbare Schritte bevorzugen;
nicht monatelang generische Plattformabstraktionen bauen. Datenquelle und Dashboard
sind modular, aber ausschließlich Pegel-Wasserstände müssen jetzt real funktionieren.

Je Meilenstein geänderte Dateien, konkrete Testbefehle, Ergebnisse und bekannte
Lücken in [PROGRESS.md](PROGRESS.md) festhalten. Tests dürfen nicht durch gelöschte
Assertions oder ignorierte Exceptions „grün“ gemacht werden.

## Produktionsfreigabe

Den Betrieb auf der Oracle-Instanz hat der Inhaber mit
[Auftrag 05](../prompts/05-oracle-betrieb.md) beauftragt. Der erste öffentliche Start und
kostenpflichtige Ressourcen bleiben an seine ausdrückliche Freigabe gebunden.
Ein erfolgreicher lokaler Lauf belegt noch keinen erfolgreichen Ubuntu-Deploy.
Ein 24h-Soak-Test ist vor einer Dauerbetriebsaussage auszuführen und zu protokollieren.
