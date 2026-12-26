# Datenstream

Modulare Datenplattform für deutschlandweite, videooptimierte Live-Dashboards.
Erstes Modul: **PEGELONLINE / Pegelmonitor**.

## Status: Development Starter Kit

Dieses Paket ist die vollständige Entwicklungsgrundlage, **noch keine ausführbare
Django-Anwendung**. Es enthält Spezifikationen, Architekturentscheidungen,
Claude-Code-Regeln, Skills, Agenten, Implementierungsaufträge und überprüfbare
Abnahmekriterien. Anwendungscode entsteht im anschließenden Implementierungsschritt.

Das Zielrepository ist `maikksmt/Datenstream`. Der Inhalt dieses Pakets behauptet
nicht, dass er bereits auf GitHub veröffentlicht wurde.

## Einrichtung nur mit dem iPhone

Die [iPhone-Anleitung](START-HIER-IPHONE.md) führt vom ZIP-Upload auf GitHub
zur Cloud-Sitzung in Claude Code. Der [Einrichtungsauftrag](prompts/00-import-starter-kit.md)
übernimmt zunächst nur dieses Kit; die Anwendung wird anschließend separat beauftragt.

## Mit Claude Code starten

Nach Übernahme des Kits in den Repository-Checkout, Claude Code im Projektordner
starten (Installation und Anmeldung werden vorausgesetzt):

```bash
cd Datenstream
claude
```

In der Sitzung diesen Auftrag senden:

```text
Lies CLAUDE.md und führe prompts/01-build-mvp.md aus. Analysiere zuerst den
aktuellen Repository-Stand. Implementiere die Meilensteine mit Tests; bleibe
nicht bei einem weiteren Plan stehen. Kein produktives Deployment und kein
YouTube-Streamstart. Halte docs/PROGRESS.md mit tatsächlichen Ergebnissen aktuell.
```

Werkzeugfreigaben bleiben wirksam. Vor ihrer Freigabe die Projektanweisungen prüfen.
Für eine neue Sitzung: [Fortsetzungsauftrag](prompts/02-resume.md).
Die Übernahme in einen vorhandenen Checkout erklärt [INSTALL.md](INSTALL.md).

## Orientierung

| Bereich | Einstieg |
| --- | --- |
| Ziele und Abnahme | [Anforderungen](docs/REQUIREMENTS.md), [Roadmap](docs/ROADMAP.md) |
| Architektur und Versionen | [Architektur](docs/ARCHITECTURE.md), [Technologie-Strategie](docs/TECH_STACK.md) |
| PEGELONLINE | [Schnittstelle](docs/PEGELONLINE.md), [Datenmodell](docs/DATA_MODEL.md) |
| API und Oberfläche | [API-Vertrag](docs/API_SPECIFICATION.md), [Dashboard](docs/DASHBOARD_SPECIFICATION.md) |
| Lokal und Ubuntu | [Lokaler Betrieb](docs/LOCAL_DEVELOPMENT.md), [Deployment](docs/DEPLOYMENT_UBUNTU.md) |
| Qualität und Sicherheit | [Tests](docs/TESTING.md), [Sicherheit](SECURITY.md) |
| Agenten und Skills | [Arbeitsablauf](docs/AGENT_WORKFLOW.md), [CLAUDE.md](CLAUDE.md) |
| Herkunft und Rechte | [Quellen](docs/SOURCES.md), [Datenquellen](docs/DATA_SOURCES.md), [Lizenzstatus](docs/LICENSING.md) |
| Nachgewiesener Stand | [Fortschritt](docs/PROGRESS.md) |

## Zielsystem

Django 5.2 LTS und Django REST Framework, PostgreSQL/PostGIS, Celery und Redis;
React/TypeScript mit MapLibre und ECharts. Entwicklung und späterer Betrieb auf
einem Ubuntu-Server über Docker Compose. Versionsfamilien sind Entscheidungen,
keine bereits installierten Abhängigkeiten. Konkrete Versionen und echte Lockfiles
entstehen erst nach einer Kompatibilitätsprüfung.

GitHub dient Versionsverwaltung und CI, nicht als Backend-Host. GitHub Pages ist
statisches Hosting und betreibt die benötigten Backend-Prozesse nicht; siehe
[GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages).

## Was heute ausführbar ist

Python 3.11 oder neuer; keine Drittanbieterpakete:

```bash
python3 scripts/validate_starter_kit.py
python3 -m unittest discover -s tests/starter_kit -v
```

Die mitgelieferte GitHub-Actions-Konfiguration prüft **nur das Starter-Kit**.
Backend-, Frontend- und Containerprüfungen folgen während der Implementierung.
Es gibt bewusst kein vorgetäuschtes `compose.yaml`, keine erfundenen Lockfiles
und keine vermeintlichen Startbefehle für eine noch nicht implementierte Anwendung.

## Fachliche Leitplanken

Messzeit, Importzeit, Datenqualität und Aktualität werden getrennt geführt.
Bundeswasserstraßen bilden nicht alle deutschen Gewässer ab. Aktuelle Einzelwerte
ergeben keine vollständige Messreihe: Historienabrufe gehören zum MVP.
Referenzwertüberschreitungen sind keine amtlichen Hochwasserwarnungen.
Demo-Daten bleiben deutlich gekennzeichnet und von Live-Daten getrennt.

Software-Lizenzentscheidung und tatsächliche Produktionsfreigabe bleiben beim
Repository-Inhaber. Die Quellen, Annahmen und Grenzen sind dokumentiert.
