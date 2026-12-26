# Datenmodell

Status: umgesetzt, siehe `backend/apps/*/models.py` und Migrationen. Fachliche Fremdschlüssel mit Indizes; konsequent timezone-aware.

| Modell | Kernfelder / Invarianten |
| --- | --- |
| DataSource | eindeutiger slug, Name, freigegebene base_url, Dokumentations-/Lizenz-URL, enabled |
| ImportRun | Quelle, Jobtyp, start/end, Status, counts, bounded errors, abgefragter Zeitraum |
| WaterBody | Quelle, external_key, shortname, longname; unique(source, external_key) |
| Station | interne UUID, Quelle, externe UUID als String, Namen, Gewässer, Punkt SRID 4326 nullable, agency, active |
| MeasurementParameter | fachlicher Code/Name, keine Annahme einer überall gleichen Einheit |
| TimeSeries | Station, externer Code, Parameter, source_unit, equidistance nullable, cursors und letzte Importzeit |
| Measurement | Zeitreihe, measured_at, Decimalwert, erster/letzter Importzeitpunkt, optionale Quellmetadaten |
| MeasurementRevision | Messung, alter/neuer Wert und Quellmetadaten, ImportRun, received_at |
| ReferenceValue | Zeitreihe, Code, Einheit, Wert, originale Gültigkeitsfelder, Inhaltsfingerprint, active |
| DashboardConfiguration | eindeutiger slug, Titel, aktiv, validierte Fokusstationen/Layoutparameter |
| HistoryGap | Zeitreihe und Zeitraum, der bei der Quelle nicht mehr abrufbar ist |
| JobLock | Name, Eigentümer, Ablaufzeit; verhindert parallele gleiche Importe |
| SourceThrottle | nächster erlaubter Abruf und Pause je Quelle, über alle Prozesse hinweg |
| HttpValidator | ETag/Last-Modified für bedingte Abrufe |
| Heartbeat | letztes Lebenszeichen von Beat und Worker |
| HourlyAggregate, DailyAggregate, CondensedDay | verdichtete Werte und Prüfstand je Reihe und Tag |
| StreamProfile, ConfigurationRevision | Streamprofil und jede gespeicherte Fassung seiner Einstellungen |
| StreamingTarget, Runner | Ausgabeziel; gemeldeter Runner mit Kapazität und Lebenszeichen |
| StreamRun | Sendesitzung; höchstens eine aktive je Profil (Constraint), Lease des Runners |
| StreamOperation | Steuerauftrag; derselbe Schlüssel wirkt höchstens einmal |
| StreamEvent, StreamSchedule, ScheduleOccurrence | Sitzungsprotokoll, Zeitplan, einzelner Termin |
| YouTubeConnection, YouTubeStream, YouTubeBroadcast | Kanal mit verschlüsselten Token, wiederverwendeter liveStream, liveBroadcast je Sitzung |
| RetentionPolicy, RetentionRun | Fristen mit Freigabe; Probelauf, Verdichtung, Löschung |
| BackupRun, Alert | Sicherung mit Nachweis je Schritt; Störung mit Stufe und Meldestand |
| AuditEvent, MetricSample | Änderungsprotokoll, Betriebsproben |

## Identität und Constraints

`Station`: unique(source, external_id). Kein Zusammenführen nach Anzeigename.
`TimeSeries`: unique(station, source_code). Einheitänderungen ausdrücklich behandeln,
nicht alte und neue Skalen mischen. Im Zweifel Serie vorübergehend blockieren und
Migration/Umrechnung dokumentieren. Externe Anbieter-ID nie mit interner ID verwechseln.

`Measurement`: unique(time_series, measured_at), zusammengesetzter B-Tree für
Zeitfenster/neueste Werte. Werte als Decimal, angemessene Präzision nach Probe
festlegen (Ausgangspunkt 14 Stellen, davon 6 Nachkommastellen). Null ist ein
fehlender Wert, nicht 0. Negative Pegel können fachlich gültig sein. Nichtendliche
Zahlen ablehnen. Messwertänderungen revisionsfähig speichern; bloß erneuter Abruf
erzeugt keine Revision. Eingehende Statusinformationen erhalten, nicht erfinden.

## Zeit und Abdeckung

`measured_at`: Zeitpunkt des Messwerts. `received_at`/Importzeiten: Datenzugang.
`latest_observed_at`: Maximum tatsächlich gespeicherter Messzeitpunkte.
`history_reconciled_until`: bis wohin ein Historienfenster erfolgreich verarbeitet
wurde, **keine Vollständigkeitsgarantie**. `last_success_at`: Zustand des Importjobs.
Ein rückdatierter Nachlieferungswert bleibt rückdatiert.

Aktualität, Datenqualität und Referenzklassifikation sind getrennte Dimensionen.
Eine gesonderte `StationStatus`-Tabelle ist vorerst nicht erforderlich; konsistente
Snapshots/Queries reichen. Ereignisdetektion (`HydrologyEvent`) folgt erst später.

## Referenzen und Geodaten

Referenzwerte nicht nur nach Kürzel überschreiben. Bezugsperiode und
Gültigkeitsangaben als originale Strings/JSON erhalten; optionale normalisierte
Datumsfelder nur bei vollständiger, eindeutiger Quellangabe. Neue Versionen
appendieren und Aktivstatus nachvollziehbar aktualisieren.

GeoJSON und PostGIS-Punkte benutzen **longitude, latitude**, SRID 4326. Kein
Deutschland-Bounding-Box-Filter als alleinige globale Validierung; Rand-/Küstenstationen
und fehlende Koordinaten separat behandeln. `tidal_classification` mit Werten
inland/tidal/unknown, Quelle der Zuordnung und Änderungszeit; nicht aus dem Namen raten.

## Lebenszyklus und Volumen

Keine physische Stationslöschung allein wegen eines fehlgeschlagenen Abrufs.
Messreihen werden nur nach ausdrücklicher Freigabe gelöscht, siehe [RETENTION.md](RETENTION.md). Beispielszenario: 1.000 Reihen * 96
Viertelstundenwerte * 365 Tage = 35.040.000 Messpunkte/Jahr; keine Aussage über
tatsächlich vorhandene PEGELONLINE-Reihen.

**Gemessen am 2026-12-26:** 226 der 739 Reihen liefern minütlich. Daraus ergeben sich rund
370.000 Werte je Tag (etwa 135 Millionen im Jahr) und bei rund 190 Byte je Wert samt Index
etwa 70 MB je Tag oder 25 GB im Jahr. Ohne freigegebene Fristen
löscht die Anwendung nichts von selbst. Queryplan und Speichernutzung messen.
Partitionierung/TimescaleDB erst per ADR bei belegtem Bedarf.

API-Aggregationen enthalten Anzahl und zeitliche Abdeckung; Lücken nicht durch
Interpolation in gespeicherte Messdaten verwandeln. Downsampling bleibt eine
Darstellung, nie Ersatz für Rohdaten ohne eigene Retentionentscheidung.
