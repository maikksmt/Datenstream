# Fortschritt und Übergabe

## Aktueller Stand

- Das MVP (M1 bis M7) ist auf dem Branch `claude/project-thread-oc30up` umgesetzt,
  ausgehend von `main` `a65233a`, und wartet als Pull Request auf die Entscheidung des Inhabers.
- Produktionsdeployment und YouTube-Stream: nicht beauftragt und nicht ausgeführt.

## Nächster konkreter Schritt

Pull Request prüfen und mergen. Danach lokal `make bootstrap` ausführen und einen
24-Stunden-Probelauf starten (Vorgehen in [TESTING.md](TESTING.md)).

## Meilensteine

| Phase | Umgesetzt | Lokal geprüft (2026-12-26) | Offen |
| --- | --- | --- | --- |
| M0 | Starter Kit | Validator, 20 Kit-Tests | – |
| M1 | Django, React, Compose, Secrets, CI | Start aus frischem Checkout (Demo), Erstimport | – |
| M2 | Datenmodell, Admin, Adapter | PostgreSQL/PostGIS-Tests | – |
| M3 | Katalog, aktuelle Werte, Historie, Jobs | Tests ohne Netz, echter Import über Worker | – |
| M4 | API v1, OpenAPI, Snapshot | API-/Schematests, p95 159 ms bei 1.000 Reihen | Last mit mehreren Nutzern |
| M5 | Dashboard und Streamansicht | 25 Unit-, 14 Browsertests, Screenshots gesichtet | Aufnahme in OBS |
| M6 | Produktions-Compose, Caddy, Backup/Restore | Stack auf localhost, Ausfälle, Restore | Ubuntu-Server, echtes Zertifikat |
| M7 | CI, Dokumentation, unabhängiges Review | alle Befunde bearbeitet | 24-Stunden-Lauf |

Den CI-Stand zeigen die Checks des Pull Requests.

## Nachweise je Anforderung

| ID | Nachweis |
| --- | --- |
| R01 | [TECH_STACK.md](TECH_STACK.md), Module unter `backend/apps/` |
| R02, R03, R08 | `backend/tests/test_adapter.py`, `test_imports.py`; echter Import: 788 Stationen, 739 W-Reihen |
| R04, R10, R13 | `frontend/e2e/dashboard.spec.ts`: keine fremden Hosts, 1920 × 1080 und 2560 × 1440 ohne Überlauf |
| R05, R06 | `backend/tests/test_domain.py`, `frontend/tests/`, Browsertests je Zustand |
| R07, R09 | `backend/tests/test_api.py`, `test_infrastructure.py`, Schemaabgleich |
| R11 | `make demo-up` aus frischem Klon, `make bootstrap` mit echter Quelle |
| R12 | `compose.production.yaml`, [DEPLOYMENT_UBUNTU.md](DEPLOYMENT_UBUNTU.md); kein Serverlauf |
| R14 | Modulbeispiel in [ARCHITECTURE.md](ARCHITECTURE.md) |
| R15 | Lockfiles, `.github/workflows/application.yml`, Wiederanlauf siehe Protokoll |
| R16 | eigene Quelle, eigene Datenbank, sichtbare Kennzeichnung; Tests zur Trennung |

## Arbeitsprotokoll (bei Implementierung fortschreiben)

Pro Eintrag: Datum und Commit/Branch, erledigte Anforderungen, geänderte Dateien,
exakte Testbefehle, Exitcodes/Ergebnisse, nicht ausgeführte Prüfungen, Blocker und
nächster eng begrenzter Schritt. Niemals eine Planung als erledigt markieren.

### 2026-12-26 — Übernahme des Starter Kits (M0)

- Branch: `claude/bold-cannon-9dk422`; das Repository war zuvor leer (keine Commits).
- Quelle: ZIP als Sitzungsanhang, nicht im Repository. Es war daher kein
  Transport-ZIP aus dem Projektbaum zu entfernen.
- 61 Dateien mit `scripts/install_into_repo.py` konfliktfrei übernommen; danach nur
  `docs/PROGRESS.md` und `docs/KIT_VERIFICATION.md` fortgeschrieben.
- Prüfungen: Validator und 20 Kit-Tests bestanden, siehe
  [KIT_VERIFICATION.md](KIT_VERIFICATION.md).
- Nicht ausgeführt: Anwendung, Docker, Browser, Ubuntu-Deployment und Stream.
- M1–M7 unverändert offen.

### 2026-12-26 — Kit-Test unabhängig vom Action-Hash

- Branch: `claude/bold-cannon-9dk422`; geändert: `tests/starter_kit/test_tools.py`.
- `test_unpinned_action_rejected` ersetzt nun jeden gepinnten Commit-Hash statt
  eines festen Werts. Anlass: Fehlschlag bei der Aktualisierung von `actions/checkout`.
- Prüfungen: Validator und 20 Kit-Tests bestanden, zusätzlich mit simuliertem
  neuem Action-Hash in einer temporären Kopie.
- Keine Anwendungsänderung; M1–M7 unverändert offen.

### 2026-12-26 — MVP M1 bis M7

- Branch: `claude/project-thread-oc30up`. Umgebung: Linux-Container mit Docker, Zugriff
  auf PEGELONLINE und die Dokumentationen war möglich. Images wurden dort mit einem
  zusätzlichen Proxy-Zertifikat gebaut, das nicht zum Repository gehört.
- Abschließende Läufe, alle mit Exitcode 0:

| Prüfung | Ergebnis |
| --- | --- |
| Ruff, Format, `makemigrations --check` | ohne Befund |
| pytest gegen PostgreSQL 17.12/PostGIS 3.7 | 190 bestanden, 1 Live-Test abgewählt |
| `pytest -m live` (zwei echte Anfragen) | 1 bestanden |
| OpenAPI-Schema gegen `frontend/openapi.yaml` | keine Abweichung |
| Typen, ESLint, Prettier, Vitest, Vite-Build | 25 Tests bestanden |
| Playwright gegen Demo aus frischem Klon | 14 bestanden |
| Kit-Validator und Kit-Tests | 62 Dateien, 20 Tests bestanden |

- Echter Erststart mit `make bootstrap`: 788 Stationen, 739 aktuelle Werte, 10 Fokusstationen
  mit 7.276 Verlaufswerten in 77 Sekunden. Danach liefen Folgeabrufe und Historienabgleich
  über Beat und Worker, einschließlich erkannter Korrekturen der Quelle.
- Produktions-Stack auf `localhost`: HTTPS, Weiterleitung, Deep-Links, Admin-Static, CSP ohne
  Konsolenfehler, `check --deploy` ohne Fehler. Redis-Ausfall: API liefert weiter.
  Datenbankausfall: 503, danach Erholung. Hart beendete Worker- und Beat-Prozesse starten neu.
- Unabhängiges Review (nur lesend): 13 Befunde, bearbeitet und mit Tests abgesichert.
  Schwerster Fund: Wochenalte Einzelwerte ließen den Sammelabruf mit wachsendem Archiv
  immer mehr Daten laden. Bewusst belassen: Bei exakt ausgerichteten Fenstern kann die
  Verlaufs-API einen Wert mehr als `expected` melden, weil beide Grenzen eingeschlossen sind.
- **Nicht geprüft:** Ubuntu-Server, öffentliches Zertifikat, OBS/YouTube, 24-Stunden-Lauf,
  Apple Silicon, Firefox und Safari, mehrere gleichzeitige Nutzer, große Restores.

## Offene Entscheidungen des Inhabers

- **Aufbewahrung:** Ohne Begrenzung wächst die Datenbank um geschätzt 25 GB im Jahr.
- Softwarelizenz, Domain und Server, externes Backupziel, Zugang für einen späteren Stream.
