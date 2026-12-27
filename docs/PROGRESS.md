# Fortschritt und Übergabe

## Aktueller Stand

- MVP und Ausbau (M1 bis M12) sind in `main`. Aufträge:
  [04](../prompts/04-control-center.md), [05](../prompts/05-oracle-betrieb.md).
- Datenstream läuft auf der Oracle-Instanz neben fremden Anwendungen: eigenes Konto, eigene
  Webseite mit Zertifikat und Passwort, Sicherung mit Restore-Probe, lokaler Teststream.
- Private Testsendung zu YouTube in 1080p30 am 2026-12-27 gelungen, danach Sendesperre an. Zwei
  lokale Streams in 720p30 liefen zehn Minuten gleichzeitig stabil.
- **Nicht geschehen:** öffentliche Sendung, Sicherung außerhalb des Servers, Neustart des
  Rechners, 24-Stunden-Lauf. Nachweise je Punkt: [ACCEPTANCE.md](ACCEPTANCE.md).

## Nächster konkreter Schritt (M13)

1. Eindruck des Inhabers zur Bildqualität einholen, danach Profil festlegen: ein Stream in
   1080p30 oder zwei in 720p30, jeweils ultrafast.
2. Vom Inhaber benötigt: Speicherziel für Sicherungen, Meldekanal, GitHub-Umgebung `production`
   mit eigenem, auf das Deployment beschränktem Schlüssel.
3. Neustart des Rechners nur zu einem vom Inhaber genannten Zeitpunkt prüfen; er betrifft auch
   die anderen Anwendungen.
4. Nach Freigabe: `scripts/soak_test.py start --hours 24`.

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
| M8 | Lizenz, Abhängigkeiten, Profile und versionierte Konfiguration | Tests | – |
| M9 | Control Center mit drei Rollen, Desktop und iPhone | Browsertests, Screenshots gesichtet | echtes iPhone |
| M10 | Runner, Encoder, Testziel, parallele Streams | Aufnahmen, Störungstests, CI auf ARM64 | Zielserver |
| M11 | YouTube: OAuth, Sendungen, Zeitpläne, Dauerbetrieb | Simulator, eine echte private Sendung | Zeitpläne und Dauerbetrieb am echten YouTube |
| M12 | Aufbewahrung, Sicherung, Meldungen, Deployment | Produktions-Stack, Restore-Probe, Rückfall | externes Ziel, echte Zustellung |
| M13 | Betrieb auf der Oracle-Instanz | Installation, HTTPS, Sicherung, lokale Teststreams und private YouTube-Sendung vom Server | öffentliche Sendung, externes Backup, Neustart, 24 Stunden |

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

### 2026-12-26 — Ausbau zur Betriebsplattform, M8 bis M12

- Branch: `claude/project-thread-5l292y`, ausgehend von `main` `5dbeaeb`.
- Umgesetzt: `backend/apps/{streams,youtube,retention,operations,control}`, `runner/`,
  `frontend/src/{control,stage}`, Produktions-Compose, `scripts/{deploy,deploy_ssh}.sh`,
  `scripts/{soak_test,stream_smoke}.py`, Workflows für CI, Deployment und Erreichbarkeit.
- Abschließende Prüfungen:

| Prüfung | Ergebnis |
| --- | --- |
| pytest gegen PostgreSQL 17/PostGIS 3.7 | 388 bestanden, 1 Live-Test abgewählt |
| Ruff, Format, `makemigrations --check` | ohne Befund |
| Runner- und Skripttests | 32 und 11 bestanden |
| Typen, ESLint, Prettier, Vitest | 35 Tests bestanden |
| Playwright in CI gegen die Demo mit echtem Runner | 19 bestanden |
| Produktions-Stack in CI auf x86-64 und ARM64, mit externer Kopie und Restore-Probe | bestanden |
| Zwei Streams 1080p30 in CI auf x86-64 und ARM64 | 30,0 Bilder/s, Aufnahmen geprüft |
| Kit-Validator und Kit-Tests | 70 Dateien, 20 Tests bestanden |

- Unabhängige Reviews (nur lesend) zu Steuerung, YouTube, Runner, Oberfläche und Betrieb; Befunde
  mit Tests behoben. Schwerste Funde im Betrieb: Eine volle Platte hätte beim Deployment `.env`
  zerstören können; ein nicht erreichbares Sicherungsziel hätte den Datenträger gefüllt.
- Beim Erproben gefunden: Der Rückfall baute den vorigen Stand zunächst aus den neuen Dateien.
- **Nicht geprüft:** alles mit „nein“ oder „offen“ in [ACCEPTANCE.md](ACCEPTANCE.md); außerdem
  Safari und ein echtes iPhone, Object Storage, echte Push- und E-Mail-Zustellung, die
  GitHub-Workflows `deploy.yml` und `monitor.yml` im echten Lauf.

## Offene Entscheidungen des Inhabers

- Merge des Pull Requests; Domain; externes Sicherungsziel; Benachrichtigungsweg.
- Freigabe der Löschfristen nach einem Probelauf im Control Center.
- Freigabe des ersten öffentlichen Starts.
