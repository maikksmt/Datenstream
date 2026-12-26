# Ubuntu-Deployment: Vorbereitung und Runbook-Vertrag

Status: Zielvorbereitung, **kein ausgeführtes Deployment**. Referenz: Ubuntu
24.04 LTS, später weitere unterstützte LTS nach Test. Der Auftrag für die MVP-
Implementierung autorisiert keine Änderung an einem echten Server.

Quellen: [Docker Ubuntu](https://docs.docker.com/engine/install/ubuntu/),
[Compose Produktion](https://docs.docker.com/compose/how-tos/production/),
[Django Checkliste](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/),
[Caddy](https://caddyserver.com/docs/).

## Vorbedingungen

Eigener Host, SSH-Schlüssel, nicht privilegierter Deploymentbenutzer,
aktualisiertes Betriebssystem, ausreichend Speicher und externer Backupzielort.
Domain/DNS und Zertifikatsbedingungen erst beim echten Deployment prüfen.
Nicht allein auf UFW vertrauen: Docker-Portpublishing und Firewallregeln zusammen
prüfen. Docker-Gruppenzugriff ist weitreichend und bewusst zu vergeben.

## Zu liefernde Konfiguration

Basis-Compose ohne öffentliche Backendports. Produktionsdatei definiert nur
Caddy auf 80/443, gebaute Frontend-/Static-Assets, Gunicorn intern, Worker,
einen Beat, PostgreSQL/PostGIS und Redis im privaten Netz. Keine Quellcode-
Bindmounts, kein Vite-/Django-Entwicklungsserver. Feste Imageversionen/Release-Digests,
Restart-Policy, Logrotation und begrenzte Healthchecks. Anwendung möglichst non-root.

Caddy liefert `/` und Frontend-Fallback für Browserrouten; `/api/`, `/admin/`,
`/health/` gehen ohne unbeabsichtigtes Prefix-Stripping an Django. `/static/`
enthält collectstatic-Ergebnis. Persistente Caddy-Zertifikatsdaten. `PUBLIC_HOST`
und Kontaktadresse konfigurieren, keine Domain im Kit erfinden. HTTPS-Proxyheader
nur akzeptieren, wenn öffentliche Clients den Backendport nicht direkt erreichen.

## Freigabesequenz beim späteren echten Auftrag

1. Repository-Commit/Release bestimmen, Backup und freien Speicher prüfen.
2. Geheimnisse außerhalb Git bereitstellen; nicht in Build-Args oder Docker-Layern.
3. Compose vollständig auflösen und prüfen; erwartete Ports/Volumes kontrollieren.
4. Images reproduzierbar bauen/pullen; DB/Redis starten und Bereitschaft abwarten.
5. Backup vor Schemaänderung; Migration kontrolliert einmalig ausführen.
6. Static-Assets bereitstellen, Web/Worker/Beat/Proxy starten bzw. aktualisieren.
7. `check --deploy` mit Produktionssettings, HTTPS/Host/CSRF, Adminlogin,
   API, Deep-Link, Datenimport und Workerherzschlag prüfen.
8. Rollback-/Restore-Punkt und tatsächliche Ergebnisse protokollieren.

Konkrete Compose-/Shell-Befehle erst eintragen, nachdem die Dateien existieren und
in einer Testumgebung geprüft wurden. Keine Behauptung einer serverseitigen
Funktionsprüfung allein aus YAML-Parsing.

## Rückfall und Wartung

Bei fehlgeschlagener Migration nicht blind alte Anwendung starten: Schema-
Kompatibilität bewerten. Rückfall per geprüftem Release oder gesichertem DB-Restore.
Wartungsfenster, Datenverlustfenster und Backups dokumentieren. Images und DB-Majors
nicht automatisch ungeprüft anheben. Restore in separater Umgebung testen.
Aufbewahrungsregeln, Protokolle und Quellenlimits beachten. Betriebshandbuch:
[OPERATIONS.md](OPERATIONS.md).
