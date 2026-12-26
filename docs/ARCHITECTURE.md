# Architektur

Status: akzeptierte Zielarchitektur. Entscheidungen: [ADRs](decisions/0001-modular-monolith.md).

## Datenfluss

```text
PEGELONLINE -> HTTP-Adapter -> validierte DTOs -> Importservices -> PostgreSQL/PostGIS
                                  ^                  |
                    Management-Commands / Celery     v
                                             abgeleitete Snapshots
                                                     |
                         Django Admin + DRF API <----+
                                                     |
                                      React + MapLibre + ECharts
                                                     |
                                      Runner (eigener Container) -> YouTube
```

Celery Beat plant, Worker führen aus. Externe HTTP-Anfragen erfolgen **außerhalb**
langer Datenbanktransaktionen. Speicherung erfolgt in kurzen konsistenten Batches.
Frontend und API lösen niemals beim Seitenaufruf flächendeckende Quellabfragen aus.

## Modulgrenzen und Codebaum

```text
backend/
  config/settings/{base,local,test,production}.py
  apps/core/           # Zeit, Health, gemeinsame kleine Hilfen
  apps/datasources/    # DataSource, ImportRun, Adapter-Verträge
    adapters/pegelonline/
  apps/hydrology/      # Station, TimeSeries, Measurement, Fachservices, API
  apps/dashboards/     # Dashboard-Katalog und Module, keine Fremdimporte
  apps/streams/        # Profile, Sitzungen, Aufträge, Zeitpläne, Runner-Schnittstelle
  apps/youtube/        # OAuth, API-Adapter, Abgleich, Kontingent, Simulator
  apps/retention/      # Fristen, Probelauf, Verdichtung, Löschung
  apps/operations/     # Störungen, Benachrichtigungen, Sicherungen
  apps/control/        # Rollen, Anmeldung, Protokoll und API des Control Centers
frontend/src/
  api/                 # API-Client und generierte Typen
  components/          # geteilte visuelle Primitive
  dashboards/hydrology/
  control/             # Control Center
  stage/               # Videoansicht für Runner und Vorschau
  maps/
  charts/
  layouts/
runner/                # Browser- und Encoder-Steuerung, nur Standardbibliothek
infrastructure/        # Caddyfile und Vorlage für die Produktionsumgebung
```

Business-Logik in expliziten Services; Queryfunktionen für Lesezugriffe.
Keine Signals für versteckte HTTP-Aufrufe oder Importketten. ORM-Modelle sind
kein öffentliches API-Schema. Kein generisches EAV-Modell für sämtliche späteren
Fachgebiete. Eine gemeinsame `DataSource` macht Energiedaten nicht zu Pegeldaten.

## Adaptervertrag

Kleine typisierte Schnittstelle für Katalog, aktuelle Werte und Zeitfensterabrufe.
Parameter: Quellenkennung, externe Stationskennung, Parameterkennung, UTC-Zeitraum.
Ergebnis: normalisierte DTOs plus Herkunft, Originaleinheit und optionaler
Quellstatus. Transportfehler, ungültige Datensätze und leere Erfolge unterscheiden.
Quellenspezifische Felder bleiben im Adapter; Hydrologie benötigt keine HTTP-URLs.

Für ein neues Thema: eigene Fach-App, eigener Adapter, explizite URL-Registrierung,
Frontend-Dashboard-Registrierung und Contract-Tests. Kein dynamisches Nachladen
von Python-Code aus der Datenbank. Ein statischer Dashboard-Katalog genügt.

### Beispiel: neue Quelle „Luftqualität“ (nicht umgesetzt)

1. Quellenprüfung in [DATA_SOURCES.md](DATA_SOURCES.md), Eintrag in `DataSource` per Migration.
2. Adapter unter `apps/datasources/adapters/<quelle>/` mit eigenen DTOs. Wiederverwendbar
   sind `DatabaseGate` (Abrufbudget), `JobLock` und `ImportRun`; HTTP-Adressen und
   Feldnamen der Quelle bleiben im Adapter.
3. Eigene Fach-App `apps/air_quality/` mit Modellen, Services, Tasks und `api/`.
   `apps/hydrology` wird weder importiert noch erweitert.
4. App in `INSTALLED_APPS`, Routen in `config/urls.py`, Jobs in `CELERY_BEAT_SCHEDULE` eintragen.
5. Damit das Thema streambar wird: ein `module.py` nach dem Muster von `apps/hydrology/module.py`
   (Anzeigeoptionen, Startbereitschaft, Daten für die Videoansicht) und Eintrag in
   `apps/dashboards/modules.py`. Profile, Steuerung und Runner bleiben unverändert.
6. Dashboard unter `frontend/src/dashboards/<thema>/` anlegen, in `DASHBOARDS` in
   `frontend/src/App.tsx` registrieren und als `DashboardConfiguration` aktivieren.
7. Adapter-Tests mit synthetischen Antworten nach dem Muster `backend/tests/test_adapter.py`.

## Laufzeit und Grenzen

Webdienst, Import-Worker, Steuerungs-Worker, genau ein Beat, Runner, Sicherungsdienst,
PostgreSQL, Redis und Reverse Proxy auf einem Host. Netze sind getrennt: Der Proxy erreicht
nur den Webdienst, der Runner weder Datenbank noch Redis. Entscheidungen zum Streaming:
[ADR 0004](decisions/0004-streaming-and-operations.md). PostgreSQL hält dauerhafte Fakten; Cacheverlust darf keinen
Messwertverlust bedeuten. Idempotente Jobs und planmäßige Reconciliation reparieren
auch verlorene Queue-Aufträge. Keine genau-einmal-Verarbeitungsbehauptung.

Frontend pollt einen konsistenten Dashboard-Snapshot alle 30 Sekunden, mit
Backoff und ohne Vollseitenreload. WebSockets sind für diese Quelle nicht nötig.
Snapshot-Felder behalten echte Messzeiten; Cache-Refresh macht alte Daten nicht frisch.
Kartenansicht und Ranglisten referenzieren denselben Snapshot-Zeitpunkt.

## Fehlerisolation

Quellausfall: letzte bekannte Werte mit Status. Datenbankausfall: Readiness 503,
keine Erfolgsmeldung. Redis-Ausfall: lesende DB-Fallbacks soweit möglich,
Scheduler-/Importerzustand sichtbar. Streamingausfall: Datenerfassung läuft weiter.
Fehlerhafte Einzelstation: Import `partial`, andere gültige Stationen bleiben nutzbar.

## Keine vorzeitigen Erweiterungen

PostGIS für Stationspunkte und spätere räumliche Abfragen; keine Partitionierung,
TimescaleDB oder separate Metrikplattform ohne gemessenen Bedarf. Drittanbieter-
Abstraktionen nur, wenn mindestens ein konkreter Anwendungsfall sie rechtfertigt.
