# Betrieb, Beobachtung und Wiederherstellung

## Zu beobachtende Signale

ImportRun-Status, letzter erfolgreicher Katalog-/Current-/Historienlauf, Request-
Latenz und Fehlerquoten, älteste nicht abgeglichene Reihe, Queue-Backlog, Beat-
und Workerherzschlag, DB-Größe, freier Speicher, API-Latenz und Browserfehler.
Messalter ist ein fachliches Signal; HTTP 200 beweist keine neuen Messungen.

Liveness prüft Prozessfähigkeit ohne externe API. Readiness prüft notwendige
interne Dienste mit kurzen Timeouts. Quellenstörung allein macht nicht zwingend
die lesende API unbereit: bekannte Werte können als alt bereitgestellt werden.
Öffentlicher Status zeigt keine internen Hostnamen, Zugangsdaten oder Stacktraces.

## Standardreaktionen

| Ereignis | Verhalten |
| --- | --- |
| Quelle down/429 | Budget reduzieren, Retry-After, Backoff; letzte Werte markieren |
| Einzelreihe ungültig | isolieren, Run partial, keine guten Werte mit null überschreiben |
| Workerabsturz | Locks verfallen kontrolliert, Run als unterbrochen erkennbar, idempotenter Neustart |
| Cache/Broker verloren | API kann DB lesen; Abgleichjobs reparieren verpasste Arbeit |
| DB knapp/voll | keine stillen Datenlöschungen; Alarm, Speicher/Retentionentscheidung |
| Browser offline | letzte Ansicht mit Alter und Offline-Banner, automatischer Reconnect |
| Streamencoder aus | Datensammlung läuft unabhängig weiter |

## Backupvertrag

Zunächst tägliches PostgreSQL-Backup und Kopie außerhalb des Hosts; RPO-Ziel 24h,
RTO erst nach Restore-Test messen. Volumes sind kein Backup. Version/Extension-
Kompatibilität, Rollen, Schema und notwendige Konfigurationsdateien berücksichtigen.
Secrets getrennt verschlüsselt sichern. Logs und Rückgabecodes kontrollieren,
leere Backups nicht als Erfolg behandeln. Aufbewahrung explizit festlegen.

Restore in frischer Testdatenbank demonstrieren; Stations-/Messwertanzahl,
Stichproben und API prüfen. Kein ungetestetes Restore-Skript auf Produktion ausführen.
Für engere Verlustgrenzen spätere WAL/PITR-Strategie separat entscheiden.

## Release-Nachweis

Commit, Imageversionen, Migrationen, Zeitpunkt, Operator, Checks, Backup-ID und
Rollbackplan protokollieren. Kein YouTube-Streamschlüssel in Logs/Screenshots.
Import- und Versionsupdates klein halten, gegen lokale Fixtures und eine
begrenzte echte Quellenprobe prüfen. Kein automatischer Veröffentlichungszeitplan
wird durch dieses Dokument eingerichtet.
