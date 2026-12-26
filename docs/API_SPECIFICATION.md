# REST-API v1

Status: umgesetzt. Verbindlich im Detail ist das aus dem Code erzeugte Schema unter
`/api/schema/`, eingecheckt als `frontend/openapi.yaml`; die CI prüft auf Abweichungen.
Alle öffentlichen Fachendpunkte sind GET/HEAD/OPTIONS; Schreiben nur über
berechtigte Admin-/Management-Aktionen. Keine öffentlichen Import-Trigger.

## Ressourcen

| Route | Zweck |
| --- | --- |
| /api/v1/dashboards/ | registrierte, aktivierte Dashboards |
| /api/v1/hydrology/stations/ | paginierte Stationsliste, Suche, Gewässer/Status/BBox |
| /api/v1/hydrology/stations/{uuid}/ | Stammdaten und verfügbare Zeitreihen |
| /api/v1/hydrology/stations.geojson | begrenzter Karten-Snapshot, keine Historie |
| /api/v1/hydrology/timeseries/{uuid}/measurements/ | Zeitfenster einer Reihe |
| /api/v1/hydrology/timeseries/{uuid}/aggregates/ | Stunden- oder Tageswerte mit Abdeckung |
| /api/v1/hydrology/dashboard/ | zusammenhängende Kennzahlen, Rankings, Fokusdaten |
| /api/v1/status/ | reduzierte Datenverfügbarkeit, keine Infrastrukturdetails |
| /api/schema/ und /api/docs/ | OpenAPI und Dokumentation; Produktion ggf. beschränken |
| /health/live/ und /health/ready/ | Liveness ohne Quellenabruf; Readiness mit kurzen internen Checks |

Fach-UUIDs sind interne IDs. Externe Stations-UUID separat als `external_id` liefern.
Pagination-Links müssen zum eigenen Service gehören; keine direkten Upstream-Links
für den Browser. Serverüberlastung oder DB-Ausfall ist kein erfolgreicher leerer Datensatz.

Karte und Kennzahlen gehören zusammen: `stations.geojson?snapshot=<snapshot_id>` liefert
die Punkte zum gleichnamigen Dashboard-Stand. `fresh_until` nennt den Zeitpunkt, ab dem
ein Wert als veraltet gilt; so altert die Anzeige auch ohne Verbindung.
`/api/docs/` ist auch in Produktion erreichbar, weil die API nur öffentliche Lesedaten
enthält. Wer das nicht möchte, sperrt den Pfad in `infrastructure/Caddyfile`.

## Control Center: `/api/control/`

Eigene Schnittstelle nur für angemeldete Konten mit Rolle; Teil desselben Schemas. Anmeldung per
Sitzung, jeder schreibende Aufruf mit CSRF-Token. Antworten sind nie zwischenspeicherbar.
Heikle Aktionen (öffentlich senden, Löschung freigeben, Kanal verbinden) verlangen zusätzlich
eine frische Passwortbestätigung. Startaufträge tragen einen Schlüssel: Wiederholungen
erzeugen keinen zweiten Encoder. Abgelehnte Aktionen ergeben 409 mit Begründung in `detail`.

| Bereich | Routen |
| --- | --- |
| Konto | `session/`, `login/`, `logout/`, `confirm/` |
| Übersicht, System | `overview/`, `setup/`, `system/`, `system/backup/`, `system/notify-test/`, `system/parallel/`, `audit/` |
| Profile | `profiles/…` mit `configuration/`, `revisions/`, `schedules/`, `readiness/`, `preview/…` |
| Steuerung | `profiles/{id}/start/`, `pause/`, `continue/`, `restart/`, `go-live/`, `stop/`; `emergency-stop/` |
| Daten | `sources/…`, `retention/…` |
| YouTube | `youtube/…` |

`/internal/…` ist die Schnittstelle des Runners mit eigenem Token. Der Proxy leitet sie nicht weiter.

## Zeit-, Zahlen- und Fehlerformate

ISO-8601-UTC-Zeitstempel mit `Z`; Anzeigeumrechnung im Frontend. Fachwerte als
Dezimalstrings mit Einheit; Kartenkoordinaten als JSON-Zahlen. Frontend konvertiert
validiert zur Darstellung, keine Berechnung mit Einheitenstrings.

Fehlerobjekt: `code`, verständliches `detail`, optionale validierte `fields`,
`request_id`; keine Tracebacks, SQL-Abfragen oder Secret-Werte. Ungültige Zeitfenster,
BBox und Sortierungen ergeben 400, unbekannte Objekte 404, Lastbegrenzung 429,
nicht bereitstehender interner Dienst 503. Begrenzte Infrastrukturausfälle können
bekannte Daten mit degradiertem Status liefern; keine Erfolgsvortäuschung ohne Daten.

## Abfragegrenzen

Stationsliste: Standard 100, Maximum 500. BBox als west,south,east,north in
EPSG:4326; Werte, Reihenfolge und Ausdehnung validieren. GeoJSON maximal 5.000
Punkte; oberhalb eine kleinere BBox verlangen, niemals still abschneiden.

Messwerte: Standard letzte 24h, maximale Raw-Spanne 7 Tage, maximal 5.000 Punkte
pro Seite mit eindeutiger Pagination. Frontend muss erforderliche Folgeseiten laden.
Aggregierte Abfragen maximal 365 Tage, Buckets hour/day, höchstens 5.000 Buckets.
Bucket enthält min/max/mean/first/last/count sowie Abdeckung. Keine Summe von
Wasserständen. Lücken sichtbar. Einheitenänderungen nicht zusammen aggregieren.
Nicht benötigte Aggregationsauflösungen erst implementieren, wenn getestet.

Dashboard-Snapshot maximal zehn Ranglisteneinträge und eine kleine definierte
Fokusauswahl; keine gesamte Datenbank serialisieren. Filter, Ordering und
Permissions explizit whitelisten. DRF-Throttling ergänzend, nicht als alleiniger
DDoS-Schutz behandeln. Cache-TTL z.B. 30 Sekunden ohne Veränderung der Messzeiten.

## Pflichtmetadaten

`generated_at`, `data_mode` (live/demo), `source`, `last_successful_import_at`,
Anzahl sichtbarer/frischer/alter/unbekannter/gestörter Stationen, Abdeckungsangabe.
Kein einzelner „Datenstand“ darf die ältesten Stationen verbergen. Pro Station:
`measured_at`, `age_seconds`, `freshness`, `quality`, `reference_state` und Einheit.
Messalter wird anhand der echten Messzeit bewertet, nicht des Snapshot-Aufbaus.

Fiktives Vertragsbeispiel, **kein aktueller Messwert**:

```json
{
  "value": "123.000000",
  "unit": "cm",
  "measured_at": "2026-01-01T10:00:00Z",
  "freshness": "fresh",
  "quality": "unverified",
  "reference_state": "unknown",
  "data_mode": "demo"
}
```

## 24h-Änderung

Letzter gültiger frischer Messwert einer Reihe minus Messwert nahe dessen
Messzeit minus 24h. Toleranz: höchstens zwei Messintervalle, maximal 60 Minuten;
bei unbekanntem Intervall konservativ 30 Minuten. Nächstgelegenen geeigneten
Zeitpunkt deterministisch wählen und beide Zeitstempel sowie tatsächliche
Zeitspanne ausgeben. Ohne geeignete Basis `null`, nicht 0. Keine Prozentänderung
relativer Pegelhöhen. Tide-/Unknown-Klassifikation im Ranking sichtbar.

## Vertragstests

Schema, Rechte, Pagination, Abfragelimits, Sortierstabilität, Zeitzonen, Decimal-
Darstellung, Nullwerte und alle Fehlerformen testen. TypeScript-Typen nach jeder
API-Änderung mit `make api-types` neu erzeugen; die CI prüft auf Drift. API-Beispiele dürfen nie als echte
Messwert-Fixtures in Live-Datenbanken geladen werden.
