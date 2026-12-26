# Betrieb, Überwachung und Wiederherstellung

## Wo man hinsieht

| Stelle | Aussage |
| --- | --- |
| Control Center → Übersicht und System | Streams, Datenalter, Dienste, Server, Sicherungen, offene Störungen |
| `/health/live/`, `/health/ready/` | Prozess; Datenbank (503) und Cache (`degraded`) |
| `docker compose ps` | Healthchecks aller Dienste |
| `manage.py check_data_freshness` | Exitcode ungleich 0, wenn zu wenig Werte aktuell sind |
| Control Center → Protokoll | wer was geändert hat |

HTTP 200 beweist keine neuen Messungen. Datenalter, Anwendung, Browser, Encoder und
YouTube-Empfang werden deshalb getrennt überwacht.

## Benachrichtigungen

Der Steuerungs-Worker prüft jede Minute und meldet eine Störung einmal, bei Verschlechterung
sofort erneut, danach täglich und am Ende die Entwarnung. Kurze Aussetzer melden nichts.

| Einrichtung in `.env` | Wirkung |
| --- | --- |
| `NOTIFY_NTFY_URL` (`https://ntfy.sh/GEHEIMES-THEMA`), optional `NOTIFY_NTFY_TOKEN` | Push aufs iPhone über die App ntfy. Wer den Themennamen kennt, liest mit: lang und zufällig wählen. |
| `NOTIFY_EMAIL_TO`, `SMTP_*` | E-Mail |
| `NOTIFY_HEARTBEAT_URL` | Aufruf je Minute an einen externen Dienst, der sich meldet, wenn der Aufruf ausbleibt |

**Der letzte Punkt ist nötig**, denn ein ausgefallener Server kann sich nicht selbst melden.
Danach „Testmeldung senden“ unter System drücken. Ergänzend prüft `.github/workflows/monitor.yml`
von außen, sobald die Variable `MONITOR_ENABLED=true` und das Secret `MONITOR_URL`
(`https://DOMAIN/health/ready/`) gesetzt sind. GitHub verspätet solche Läufe und schaltet sie nach
60 Tagen ohne Aktivität im Repository ab; sie ersetzen den externen Dienst nicht.

## Sicherungen

Der Dienst `backup` läuft täglich zur Zeit `BACKUP_TIME`, nach einem Ausfall sofort, nach einem
Fehlschlag stündlich:

1. `pg_dump` aus einem festen Schnappschuss, Prüfung des Archivs auf die wichtigen Tabellen.
2. Verschlüsselte Kopie mit restic an das externe Ziel; dort bleiben 7 Tages-, 4 Wochen- und
   6 Monatsstände (`BACKUP_KEEP_*`).
3. Alle `BACKUP_VERIFY_DAYS` Tage die **Restore-Probe**: Die externe Kopie wird zurückgeholt, in
   eine eigene leere Datenbank eingespielt und gegen die Zeilenzahlen des Schnappschusses
   verglichen. Danach wird nur diese Prüfdatenbank gelöscht.

Die Systemseite zeigt für jeden Lauf getrennt: erstellt, extern kopiert, Restore geprüft. Ohne
externes Ziel erscheint dauerhaft ein Hinweis; eine Datei auf demselben Server ist keine Sicherung
gegen dessen Verlust.

### Externes Ziel: Oracle Object Storage

Kostenlos sind laut [Oracle](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
20 GB und 50.000 Anfragen je Monat. Bucket (privat) und „Customer Secret Key“ in der Konsole anlegen, dann
nach dem [S3-Endpunkt](https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/s3compatibleapi.htm):

```text
RESTIC_REPOSITORY=s3:https://NAMESPACE.compat.objectstorage.REGION.oci.customer-oci.com/BUCKET
BACKUP_S3_KEY_ID=…
BACKUP_S3_SECRET=…
BACKUP_S3_REGION=REGION
```

Dieses Ziel liegt außerhalb der Instanz, aber im selben Oracle-Konto. Gegen den Verlust des
Kontos hilft nur ein Ziel bei einem anderen Anbieter. Geprüft ist bisher ein lokales
restic-Repository, Object Storage noch nicht.

### Befehle

```bash
export COMPOSE_FILE=compose.yaml:compose.production.yaml   # lokal: compose.local.yaml
docker compose exec backup python manage.py run_backups --once --verify   # sofort, mit Probe
docker compose exec backup restic snapshots
docker compose exec backup restic restore latest --target /backups/geholt
scripts/backup.sh /pfad                                    # Archiv auf den Host
scripts/restore.sh /pfad/datenstream-….dump                # in eine NEUE Datenbank
```

`restore.sh` überschreibt nie eine vorhandene Datenbank und nennt am Ende den Schritt zum
Umschalten.

**Kompletter Verlust des Servers:** neu installieren wie in
[DEPLOYMENT_UBUNTU.md](DEPLOYMENT_UBUNTU.md), aber die gesicherte `.env` verwenden; Archiv mit
restic holen, mit `restore.sh` einspielen, `POSTGRES_DB` umstellen, neu starten.

## Standardreaktionen

| Ereignis | Verhalten |
| --- | --- |
| Quelle gestört oder drosselt | Budget senken, warten, letzte Werte gekennzeichnet weiter zeigen |
| einzelne Reihe ungültig | isolieren, Lauf „teilweise“, gute Werte bleiben |
| Worker stürzt ab | Sperren verfallen, nächster Lauf setzt fort |
| Redis weg | Anzeige liest aus der Datenbank; laufende Streams senden weiter |
| Speicherplatz unter 20 % | Meldung; unter 10 % erneut. Es wird nichts ohne Freigabe gelöscht, siehe [RETENTION.md](RETENTION.md) |
| Browser oder Encoder fällt aus | begrenzte Neustarts, siehe [STREAMING.md](STREAMING.md) |

Containerprotokolle sind je Dienst auf 5 × 10 MB begrenzt. Zugangsdaten, OAuth-Token und
Streamschlüssel werden vor dem Protokollieren entfernt.

## Konten und Schlüssel

- `make control-account NAME=anna ROLE=Operator` lokal, auf dem Server
  `docker compose exec web python manage.py set_control_account NAME --role ROLLE`.
- `manage.py rotate_credentials_key` verschlüsselt gespeicherte Zugangsdaten neu: neuen Schlüssel
  in `CREDENTIALS_KEYS` voranstellen, neu starten, Befehl ausführen, alten entfernen.

## Für jede Änderung festhalten

Commit, Migrationen, Zeitpunkt, Prüfungen, Sicherung und Rückweg. Kein Streamschlüssel in
Protokollen oder Screenshots.
