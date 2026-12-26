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

### Vorhandene Prüfstellen

| Stelle | Aussage |
| --- | --- |
| `docker compose ps` | Healthchecks aller Dienste, auch Worker und Beat |
| `/health/live/`, `/health/ready/` | Prozess; Datenbank (503) und Cache (`degraded`) |
| `/api/v1/status/` | Importzustand, Abdeckung und Lebenszeichen des Zeitplans |
| `manage.py check_data_freshness` | für Cron/Monitoring, Exitcode ungleich 0 bei Problemen |
| Verwaltung, „Importläufe“ | Ergebnis, Zähler und bis zu 25 Fehler je Lauf |

Eine Benachrichtigung ist nicht eingerichtet.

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

### Befehle

```bash
export COMPOSE_FILE=compose.yaml:compose.production.yaml   # lokal: compose.local.yaml
scripts/backup.sh /sicherer/pfad
scripts/restore.sh /sicherer/pfad/datenstream-….dump
```

`backup.sh` schreibt ein PostgreSQL-Archiv und verwirft es, wenn die Messwerttabelle
fehlt. `restore.sh` legt immer eine **neue** Datenbank an, überschreibt nie eine
vorhandene und zeigt danach Anzahl und jüngste Messung. Für tägliche Sicherungen den
ersten Befehl per Cron oder systemd-Timer aufrufen, Ergebnis verschlüsselt auf ein anderes
System kopieren und alte Dateien nach eigener Regel löschen.

Geprüft am 2026-12-26 mit echten Daten: 788 Stationen und 8.015 Messwerte gesichert,
in eine neue Datenbank eingespielt und dort über die API gelesen; je rund eine Sekunde.
Für große Bestände ist die Dauer noch zu messen.

## Release-Nachweis

Commit, Imageversionen, Migrationen, Zeitpunkt, Operator, Checks, Backup-ID und
Rollbackplan protokollieren. Kein YouTube-Streamschlüssel in Logs/Screenshots.
Import- und Versionsupdates klein halten, gegen lokale Fixtures und eine
begrenzte echte Quellenprobe prüfen. Kein automatischer Veröffentlichungszeitplan
wird durch dieses Dokument eingerichtet.
