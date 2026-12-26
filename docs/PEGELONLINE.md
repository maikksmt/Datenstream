# PEGELONLINE-Integration

Status: umgesetzt in `backend/apps/datasources/adapters/pegelonline/` und
`backend/apps/hydrology/services/`. Basis:
`https://pegelonline.wsv.de/webservices/rest-api/v2`.
Offizielle Referenzen: [API](https://pegelonline.wsv.de/webservice/dokuRestapi),
[Leitfaden](https://pegelonline.wsv.de/webservice/guideRestapi),
[Nutzungsbedingungen](https://pegelonline.wsv.de/gast/nutzungsbedingungen).

## Verifizierte Schnittstellenmerkmale

Keine Authentifizierung erforderlich. Stations-UUID als externe Identität,
Koordinaten in WGS84. JSON-Zeitstempel besitzen Zeitzonenoffset. `equidistance`
bezeichnet Minuten; Einheit steht an der Zeitreihe. Aktuelle Werte und historische
Messwerte sind unterschiedliche Ressourcen. Source-Status ist keine allgemeine
Warnstufe. Vor Implementierung Details erneut an der offiziellen Dokumentation prüfen.

```text
/stations.json?includeTimeseries=true&includeCharacteristicValues=true
/stations.json?includeTimeseries=true&includeCurrentMeasurement=true
/stations/{uuid}/W/measurements.json?start={encoded_iso_timestamp}&end={encoded_iso_timestamp}
```

`start`/`end` über Queryparameter des HTTP-Clients encodieren, nicht per unsicherer
Stringverkettung. W ist der MVP-Parameter. Zusätzliche Reihen entdecken und
Metadaten erhalten, nicht ihre Verfügbarkeit oder Kürzel pauschal voraussetzen.

**Historiengrenze:** Die Detaildokumentation nennt 31 Tage, der Leitfaden 30 Tage.
Konservatives eigenes Abruflimit: 30 Tage. Keine Garantie unbegrenzter historischer
Verfügbarkeit. Ältere Werte nur aus dem eigenen Archiv oder einem gesondert
geprüften Archivdienst; Datenlücken nicht erfinden oder still auffüllen.

## Eigenes Importschema (Vorgaben, keine Anbieterquoten)

| Aufgabe | Standard |
| --- | --- |
| Katalog und Referenzmetadaten | alle 24 Stunden |
| Aktuelle Sammelwerte | alle 5 Minuten |
| Historienabgleich aktiver W-Reihen | stündlich, über Queue verteilt |
| Erster Historienimport | 48 Stunden, begrenzte Batches |
| Korrekturfenster beim Abgleich | mindestens 24 Stunden überlappend |
| Globales Abrufbudget | maximal 30 Requests/Minute, höchstens 2 gleichzeitig |
| Verbindungs-/Lese-Timeout | 5 / 30 Sekunden |
| Retries | maximal 3, exponentiell mit Jitter; Retry-After berücksichtigen |

Beim Initialimport alle Metadaten und aktuelle W-Werte bereitstellen. Historie
zunächst für Fokusstationen und anschließend kontrolliert für alle aktiven W-Reihen
nachladen. Bis dahin im Dashboard ausdrücklich „Historie wird aufgebaut“ anzeigen.
Keine Tausenden gleichzeitigen Tasks; globale Quote auch über mehrere Worker hinweg.
Headers für Cachegültigkeit und bedingte Requests berücksichtigen; erhaltene
ETags/Last-Modified nutzen, soweit die Quelle sie liefert. 429 und 5xx anders
behandeln als 400/404; Schemafehler nicht endlos erneut versuchen.

## Algorithmus und Wiederanlauf

1. Quellen-/Job-Lock mit begrenzter Lebensdauer und eindeutiger Eigentümerkennung
   erwerben. Genau ein Beat; parallele manuelle und geplante Jobs ebenfalls absichern.
2. HTTP-Antwort außerhalb der DB-Transaktion laden und validieren. Unbekannte Felder
   tolerieren; falsche Pflichtfelder isoliert melden. Keine TLS-Prüfung abschalten.
3. Stations- und Zeitreihenidentität quellenbezogen auflösen. Fehlende Koordinaten
   erhalten, aber nicht an künstlicher Position auf der Karte anzeigen.
4. Messungen nach `(time_series, measured_at)` upserten. Gleicher Wert: keine
   neue fachliche Messung. Korrigierter Wert: Update plus Revision. Spät eintreffende
   ältere Messung darf den neuesten Stationswert nicht zurücksetzen.
5. `history_reconciled_until` separat von `latest_observed_at` führen. Der neueste
   Sammelwert beweist nicht, dass dazwischen keine historischen Werte fehlen.
6. Historienfenster ab letztem erfolgreich abgeglichenem Zeitraum minus Überlappung
   anfordern. Bei langer Unterbrechung auf das Quellenlimit begrenzen und
   nicht wiederherstellbare ältere Lücke protokollieren.
7. Cursor erst nach erfolgreicher Speicherung des Zeitfensters fortschreiben.
   Leeres Quellfenster als erfolgreich abgefragt, nicht als vollständig gemessen
   behandeln. Abdeckung/Fehlstellen getrennt erfassen.
8. ImportRun mit Zählern und Fehlern abschließen, Cache erst nach Commit invalidieren.
   Locks im Erfolgs-/Fehlerpfad eigentümergebunden lösen. Abgestürzte Runs erkennbar halten.

Keine Gesamttransaktion über alle Stationen oder Netzwerkaufrufe. Ein Ausfall
einer Station darf andere gültige Reihen nicht verwerfen. Ein unvollständiger
Katalogabruf löscht niemals vermeintlich verschwundene Stationen.

## Semantik und Zustände

Quelle liefert unter anderem `stateMnwMhw` und `stateNswHsw`. Originalzustände
`low`, `normal`, `high`, `unknown`, `commented`, `out-dated` bewahren;
unbekannte zukünftige Werte defensiv als unbekannt behandeln. Historische
Messpunkte besitzen nicht zwingend dieselben Statusinformationen wie aktuelle Werte.

Eigene Frischebewertung: `freshness_limit = max(3 * equidistance, 30 Minuten)`;
bei unbekanntem Intervall konfigurierbar 60 Minuten. Das ist eine eigene
Darstellungsregel, keine PEGELONLINE-Grenze. Status und Messalter getrennt liefern.
Werte in der Zukunft jenseits einer kleinen dokumentierten Uhrtoleranz quarantänisieren.

Absolute Pegelstände verschiedener Stationen nicht als Gefahrenranking nutzen.
Pegelnullpunkt ist nicht die Wasseroberfläche über Meer. MHW/HSW sind keine
amtlichen Hochwassermeldestufen. Tidebeeinflusste und ungeklärte Stationen in
Änderungsrankings kennzeichnen bzw. getrennt darstellen. Referenzwerte mit ihren
Gültigkeits-/Bezugsangaben behalten; Jahres-/Monatsangaben nicht zu erfundenen
Tageszeitstempeln präzisieren.

## Pflichtprüfungen

Dubletten, Korrekturen, Reihenfolge, leere Werte, negative gültige Pegel,
Sommerzeitwechsel, falsche Offsets, Teilfehler, unbekannte Zustände, Quotes,
Timeout/429/5xx, Quelle nicht erreichbar, Cursor nach Teilfehler, spätere
Zwischenwerte und Neustart während eines Jobs. Normale Tests verwenden lokale
Fixtures; ein opt-in Smoke-Test höchstens wenige echte Requests.
