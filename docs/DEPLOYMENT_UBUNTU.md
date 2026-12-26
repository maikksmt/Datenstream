# Ubuntu-Deployment

Status: Der Produktions-Stack wurde am 2026-12-26 lokal mit `PUBLIC_HOST=localhost`
und dem internen Zertifikat von Caddy geprüft. **Auf einem Ubuntu-Server wurde noch
nichts ausgerollt**, auch Let's Encrypt, DNS und Firewall sind ungeprüft. Ein echtes
Deployment braucht einen eigenen Auftrag.

Quellen: [Docker auf Ubuntu](https://docs.docker.com/engine/install/ubuntu/),
[Compose in Produktion](https://docs.docker.com/compose/how-tos/production/),
[Django-Checkliste](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/),
[Caddy](https://caddyserver.com/docs/).

## Vorbedingungen

- Ubuntu 24.04 LTS auf x86-64 mit aktueller Docker Engine und Compose-Plugin.
- Eigener, nicht privilegierter Benutzer mit SSH-Schlüssel. Zugriff auf Docker entspricht
  Root-Rechten und ist bewusst zu vergeben.
- Domain, die auf den Server zeigt; Ports 80 und 443 erreichbar. Docker umgeht UFW-Regeln
  bei veröffentlichten Ports, deshalb die Firewall des Anbieters mit prüfen.
- Speicherplatz: Bei allen Stationen wächst die Datenbank um rund 25 GB im Jahr, siehe
  [DATA_MODEL.md](DATA_MODEL.md). Zielort für Backups außerhalb des Servers.

## Aufbau

Öffentlich ist nur Caddy. Es liefert das gebaute Frontend und die Static-Dateien und
leitet `/api/`, `/admin/` und `/health/` unverändert an Gunicorn weiter. Anwendungs-
container laufen ohne Root, ohne Capabilities und mit schreibgeschütztem Dateisystem.
Bei fehlenden oder unsicheren Pflichtwerten bricht der Start ab.

## Erste Installation

```bash
git clone https://github.com/maikksmt/Datenstream.git && cd Datenstream
scripts/init-env.sh .env infrastructure/production.env.example
nano .env      # PUBLIC_HOST, TLS_EMAIL und RELEASE (git rev-parse --short HEAD) eintragen
export COMPOSE_FILE=compose.yaml:compose.production.yaml

docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 300
docker compose exec web python manage.py check --deploy
docker compose exec web python manage.py createsuperuser
```

Die Importe starten von selbst, sobald der Worker läuft. `check --deploy` meldet zwei
bewusste Hinweise zu HSTS für Subdomains und Preload (W005, W021).

Danach prüfen: Startseite, `/dashboards/pegel/` direkt aufrufen, `/health/ready/`,
Anmeldung unter `/admin/`, `docker compose ps` (alles `healthy`) und nach einigen
Minuten `docker compose exec web python manage.py check_data_freshness`.

## Aktualisieren

```bash
export COMPOSE_FILE=compose.yaml:compose.production.yaml
scripts/backup.sh /sicherer/pfad          # vor jeder Aktualisierung
git fetch && git switch --detach <commit-oder-tag>
nano .env                                 # RELEASE auf den neuen Stand setzen
docker compose up -d --build --wait --wait-timeout 300
```

Migrationen laufen dabei genau einmal vor Web, Worker und Beat. Während des Wechsels ist
die Seite kurz nicht erreichbar; offene Dashboards verbinden sich danach selbst neu.

## Zurückrollen

- **Ohne neue Migration:** vorigen Commit auschecken, `RELEASE` zurücksetzen, `up -d`.
- **Mit neuer Migration:** nicht einfach alten Code starten. Sicherung mit
  `scripts/restore.sh DATEI` in eine neue Datenbank einspielen, deren Namen als
  `POSTGRES_DB` in `.env` eintragen, alten Commit und `RELEASE` setzen, `up -d`.
  Die bisherige Datenbank bleibt erhalten; Werte seit der Sicherung lädt der Abgleich bis
  zu 30 Tage zurück selbst nach.

PostgreSQL-Hauptversionen nie nur durch Ändern des Image-Tags wechseln.

## Vor dem Dauerbetrieb noch offen

24-Stunden-Probelauf, Regel zur Datenaufbewahrung, automatisches externes Backup,
Benachrichtigung bei Ausfall und gegebenenfalls Zugriffsschutz für `/admin/`.
