# Lokaler Betrieb: umzusetzender Startvertrag

**Noch kein ausführbarer Anwendungs-Quickstart.** Dieser Vertrag beschreibt,
welche Dateien und getesteten Befehle M1–M7 liefern müssen.

## Voraussetzungen und Ziel

Docker Engine/Desktop mit Compose-Plugin; Linux/macOS, Windows vorzugsweise WSL2.
Optional native Python-/Node-Entwicklung, aber Docker ist der Referenzpfad.
Der Anwender soll ohne Cloudkonto und ohne Datenanbieter-Key starten können.
GitHub-Anmeldung wird nur für den privaten Zugriff oder Push benötigt.

## Erwartete Dienste

`db` (PostgreSQL/PostGIS), `redis`, `web` (Django), `worker`, `beat`, `frontend`
(Vite im Entwicklungsprofil) und optional `proxy`. Compose-Dateien:
`compose.yaml` als Basis ohne Host-Portfreigaben, `compose.local.yaml` für lokale
Freigaben/Bind-Mounts, separate `compose.production.yaml` für Produktion.
Keine automatische `compose.override.yaml`, deren Ports unbemerkt in Produktion landen.

Im lokalen Profil Hostports auf 127.0.0.1 binden. Browserzugang vorzugsweise über
localhost:8080 bzw. dokumentierten Vite-Proxy zur eigenen API; kein freizügiges
CORS für alle Origins. Persistente Datenvolumes. Healthchecks und begrenzte
Start-Wartezeiten statt willkürlicher Sleeps. Genau ein Beat-Prozess.

## Zu implementierender Erststart

1. `.env.example` in `.env` übernehmen, zufällige lokale Secrets erzeugen und validieren.
2. Images bauen, DB/Redis gesund starten, Migrationen **einmal** ausführen.
3. Anwendung, Worker und Beat starten; keine Migrationen in jedem Worker-Entrypoint.
4. Superuser interaktiv erzeugen; keine Standardzugangsdaten.
5. Management-Command für Katalog/aktuelle Werte und begrenzten 48h-Backfill ausführen.
6. Dashboard öffnen; zunächst Aufbauzustand, danach echte Messungen/Verläufe sehen.

Ein idempotentes, lesbares Bootstrap-Skript oder Make-Target soll diesen Ablauf
unterstützen. Fehler abbrechen und erklären, keine Daten löschen. Der endgültige
README-Quickstart muss exakt diesen Ablauf in einem frischen Checkout nachweisen.

## Ziel-Management-Commands

`sync_pegelonline_stations`, `fetch_pegelonline_current`,
`backfill_pegelonline --hours 48`, `reconcile_pegelonline`, `check_data_freshness`.
Optionale `--station`-/`--limit`-Argumente für begrenzte Tests. Diese Namen sind
Vorgaben, noch keine vorhandenen Kommandos. Fehlercodes sinnvoll setzen; Ausgabe
ohne Secrets. Sync-Services sowohl aus Commands als auch Celery nutzen.

## Betrieb und Fehlerfälle

Dokumentieren: Start, Stop ohne Volume-Löschung, Logs, Migration, Tests, gezielter
Import, vollständiger Rebuild, Datenbackup und Wiederanlauf. `down -v` niemals
als normalen Stop empfehlen. Leere/alte Daten dürfen den Browser nicht in einen
Lade-Spinner ohne Erklärung sperren. Demo-Modus ist gesondert aktiviert, nicht
als Ersatz für gescheiterte Live-Imports versteckt.
