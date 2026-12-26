# Lokaler Betrieb

Referenzweg ist Docker Compose über das `Makefile`; `make help` zeigt alle Befehle.
Voraussetzungen: Docker mit Compose-Plugin und Make unter Linux, macOS oder WSL2. Für
Frontend- und Browsertests zusätzlich Node (Version in `frontend/.node-version`).

## Erststart

```bash
make bootstrap
```

Der Befehl ist beliebig wiederholbar, löscht nichts und bricht bei Fehlern ab:

1. `.env` mit zufälligen Secrets erzeugen, falls sie fehlt.
2. Images bauen, Datenbank und Redis starten, Migrationen genau einmal ausführen.
3. Stationskatalog und aktuelle Werte abrufen, dann 48 Stunden für die Fokusstationen.
4. Worker, Beat und Oberfläche starten.

Danach lädt der Worker die übrigen Verläufe mit höchstens 30 Anfragen je Minute nach.
Ein Konto für die Verwaltung legt `make superuser` an; Standardzugänge gibt es nicht.

## Dienste

| Dienst | Aufgabe | Erreichbar |
| --- | --- | --- |
| `frontend` | Vite, leitet `/api`, `/admin`, `/static` und `/health` weiter | `127.0.0.1:8080` |
| `web` | Django | `127.0.0.1:8000` |
| `worker`, `beat` | Importe und Zeitplan, genau ein Beat | intern |
| `control-worker` | Zeitpläne, YouTube-Abgleich, Meldungen | intern |
| `runner`, `stage`, `rtmp-sink` | Browser und Encoder, Videoansicht, lokales Testziel | intern |
| `db`, `redis` | PostgreSQL/PostGIS, Broker und Cache | intern |

Ports lassen sich in `.env` ändern: `LOCAL_HTTP_PORT`, `LOCAL_API_PORT`. `compose.yaml`
allein gibt keine Ports frei und wird immer mit `compose.local.yaml` oder
`compose.production.yaml` kombiniert.

Änderungen an Backend- und Frontendcode wirken sofort, nur Worker und Beat brauchen einen
Neustart: `docker compose -f compose.yaml -f compose.local.yaml restart worker beat`.
Nach Änderungen an Abhängigkeiten oder Migrationen `make up` ausführen.

## Import-Befehle

Aufruf jeweils mit
`docker compose -f compose.yaml -f compose.local.yaml exec web python manage.py …`

| Befehl | Zweck |
| --- | --- |
| `sync_pegelonline_stations` | Katalog und Kennwerte |
| `fetch_pegelonline_current` | aktuelle Werte, eine Anfrage |
| `backfill_pegelonline --hours 48 [--focus \| --station UUID] [--limit N]` | festes Zeitfenster |
| `reconcile_pegelonline [--station UUID] [--limit N]` | Abgleich ab dem letzten Stand |
| `check_data_freshness` | Datenalter; Exitcode ungleich 0, wenn zu wenig frisch ist |

Ohne `--focus`, `--station` oder `--limit` fragt der Backfill alle 739 Reihen einzeln ab.

## Demo

`make demo-up` startet ein getrenntes Compose-Projekt mit eigener Datenbank, fiktiven
Stationen und fester Uhr auf <http://localhost:8081>. Live-Importe sind dort gesperrt.

Die Demo enthält zwei Streamprofile und einen YouTube-Simulator. Ein Konto dafür:
`docker compose -p datenstream-demo … exec web python manage.py set_control_account NAME --role Administrator`;
`make e2e` und `make stream-smoke` legen sich ihres selbst an.

## Stoppen, Sichern, Aufräumen

`make down` stoppt und behält alle Daten. `scripts/backup.sh` und `scripts/restore.sh`
beschreibt [OPERATIONS.md](OPERATIONS.md); lokal davor
`export COMPOSE_FILE=compose.yaml:compose.local.yaml` setzen. `docker compose … down -v`
löscht die Datenbank unwiderruflich und ist kein normaler Stop.

## Wenn etwas nicht klappt

| Zeichen | Vorgehen |
| --- | --- |
| „Erster Import“ bleibt stehen | `make logs`, dann `make check-data` |
| „Abruf gestört“ | Netzwerkzugriff auf `pegelonline.wsv.de` prüfen; alte Werte bleiben sichtbar |
| „password authentication failed“ | `.env` wurde neu erzeugt, die Datenbank kennt noch das alte Passwort: alte `.env` zurückholen |
| Port belegt | `LOCAL_HTTP_PORT` in `.env` ändern |
| Karte fehlt | Browser ohne WebGL 2 oder abgeschaltete Hardwarebeschleunigung |
