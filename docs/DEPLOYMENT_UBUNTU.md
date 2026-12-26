# Deployment auf einem Linux-Server

Status 2026-12-26: Produktions-Stack, Deployment-Skript und Rückfall sind lokal geprüft, der
Stack zusätzlich in CI auf x86-64 und ARM64. **Auf der Oracle-Instanz wurde noch nichts
ausgerollt.** Den Stand je Punkt führt [ACCEPTANCE.md](ACCEPTANCE.md).

Quellen: [Docker auf Ubuntu](https://docs.docker.com/engine/install/ubuntu/),
[Compose in Produktion](https://docs.docker.com/compose/how-tos/production/),
[Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm),
[GitHub-Umgebungen](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).

## Vorbedingungen

- Linux auf x86-64 oder ARM64, aktuelle Docker Engine mit Compose-Plugin, Git.
- Gemessener Grundbedarf der Dienste ohne Stream rund 0,9 GB Speicher, je 1080p-Stream
  zusätzlich rund ein Kern und 1 GB. Mindestens 6 GB frei für einen Build.
- Domain, die auf den Server zeigt. Ports 80 und 443 (TCP, 443 auch UDP) erreichbar.
- Kein anderer Webserver auf 80 und 443. Laufen auf dem Server schon
  andere Anwendungen, gilt stattdessen [DEPLOYMENT_SHARED.md](DEPLOYMENT_SHARED.md).
- Eigenes Konto für den Betrieb. Zugriff auf Docker entspricht Root-Rechten.

### Oracle Always Free

Laut Dokumentation (abgerufen 2026-12-26) sind kostenlos: ARM-Instanzen `VM.Standard.A1.Flex`
bis zusammen 2 OCPU und 12 GB, bis zu zwei `VM.Standard.E2.1.Micro` (1/8 OCPU, 1 GB),
200 GB Blockspeicher, 20 GB Object Storage, 10 TB ausgehende Daten je Monat. Ein Dauerstream
mit 8 Mbit/s überträgt rund 2,6 TB im Monat.

- **Eine E2.1.Micro reicht für einen Stream nicht aus.** Die Messwerte oben schließen das aus.
- Oracle kann dauerhaft unbeschäftigte Always-Free-Instanzen zurückfordern. Ein laufender
  Stream lastet die Instanz aus; ohne Stream ist das Risiko real.
- Verbrauchte Kontingente der eigenen Tenancy zeigt nur die Oracle-Konsole unter „Limits, Quotas
  and Usage“. Von außen sind sie nicht überprüfbar.

### Firewall, ohne sich auszusperren

Freigaben sind an zwei Stellen nötig: in der Security List oder Network Security Group des
Netzes (eingehend 80/tcp, 443/tcp, 443/udp) und auf dem Server. Von Docker veröffentlichte
Ports laufen an der `INPUT`-Kette vorbei; bestehende Regeln für SSH bleiben unberührt. Regeln
nie vollständig leeren. Vor jeder Änderung eine zweite SSH-Sitzung offen halten.

## Erste Installation

```bash
git clone https://github.com/maikksmt/Datenstream.git && cd Datenstream
scripts/init-env.sh .env infrastructure/production.env.example
nano .env          # PUBLIC_HOST und TLS_EMAIL eintragen, RELEASE=erster-start
scripts/deploy.sh  # baut und startet den aktuellen Stand von main

export COMPOSE_FILE=compose.yaml:compose.production.yaml
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py set_control_account NAME --role Administrator
```

`.env` danach außerhalb des Servers sichern, zum Beispiel im Passwortmanager. Ohne
`RESTIC_PASSWORD` ist keine externe Sicherung lesbar, ohne `CREDENTIALS_KEYS` muss YouTube nach
einer Wiederherstellung neu verbunden werden.

Prüfen: Startseite, `/control/`, `/health/ready/`, `docker compose ps` (alles `healthy`), nach
einigen Minuten `docker compose exec web python manage.py check_data_freshness`.

## Aktualisieren

`scripts/deploy.sh` holt `main`, sichert die Datenbank nach `backups/deploy/`, baut, schaltet um
und wartet auf alle Healthchecks. Laufende Streams werden dabei kurz unterbrochen und mit
„Dauerbetrieb“ im Profil in derselben Sendung fortgesetzt, sonst beendet. Einzelheiten stehen in der Protokolldatei neben der Sicherung.

- Build gescheitert: Der bisherige Stand läuft unverändert weiter.
- Neuer Stand wird nicht bereit und enthält keine Migration: Der vorige wird wieder gestartet.
- Neuer Stand wird nicht bereit und enthält eine Migration: Das Skript hält an. Alter Code passt
  dann nicht zum neuen Schema. Entweder nach vorn reparieren oder:

```bash
scripts/restore.sh backups/deploy/DATEI.dump alter_stand   # legt eine NEUE Datenbank an
nano .env                                                  # POSTGRES_DB=alter_stand, RELEASE=<alter Commit>
git switch --detach <alter Commit>
docker compose up -d --build --wait
```

Die bisherige Datenbank bleibt erhalten. Werte seit der Sicherung lädt der Abgleich bis zu
30 Tage zurück nach.

## Automatisch über GitHub Actions

Das Repository ist öffentlich. Deshalb gilt:

| Schutz | Umsetzung |
| --- | --- |
| Forks und Pull Requests kommen nicht an Zugangsdaten | eigener Workflow, startet nur nach erfolgreichem Push auf `main`; Secrets liegen in der Umgebung `production` |
| Jeder Lauf braucht eine Freigabe | „Required reviewers“ der Umgebung |
| Der Schlüssel öffnet keine Shell | `restrict,command=…` in `authorized_keys` |
| Nur Commits aus `main` | das Skript auf dem Server prüft es selbst noch einmal |
| Keine Interna im öffentlichen Protokoll | nur kurze Statuszeilen, Einzelheiten bleiben auf dem Server |

Einmalig einrichten:

1. Auf dem eigenen Rechner ein eigenes Schlüsselpaar nur hierfür erzeugen:
   `ssh-keygen -t ed25519 -N '' -C github-actions -f datenstream-deploy`.
2. Auf dem Server beim Betriebskonto in `~/.ssh/authorized_keys` **eine Zeile ergänzen**
   (vorhandene Zeilen nicht verändern), mit dem Inhalt von `datenstream-deploy.pub`:
   `restrict,command="/PFAD/Datenstream/scripts/deploy_ssh.sh" ssh-ed25519 AAAA… github-actions`
3. In GitHub unter Settings → Environments die Umgebung `production` anlegen: „Required
   reviewers“ mit dem eigenen Konto, „Deployment branches“ nur `main`, Umgehung durch
   Administratoren abschalten. „Prevent self-review“ bleibt aus, sonst kann niemand freigeben.
4. Dort die Secrets `DEPLOY_SSH_KEY` (privater Schlüssel), `DEPLOY_TARGET` (`konto@host`) und
   `DEPLOY_KNOWN_HOSTS` (Zeile aus der eigenen, bereits geprüften `known_hosts`) eintragen.
5. Unter Settings → Secrets and variables → Actions → Variables `DEPLOY_ENABLED=true` setzen.
6. Die lokale Datei des privaten Schlüssels löschen.

Ausschalten: `DEPLOY_ENABLED` löschen und die Zeile aus `authorized_keys` entfernen.

## Neustart des Servers

Alle Dienste haben `restart: unless-stopped`; Docker muss beim Systemstart starten
(`sudo systemctl enable docker`). Sendungen mit „Dauerbetrieb“ werden
fortgesetzt, bewusst gestoppte bleiben gestoppt. Lokal geprüft durch Neustart der Docker Engine: nach 17 Sekunden waren alle
elf Dienste wieder bereit.

## Dauerlauftest

```bash
scripts/soak_test.py start --hours 24      # misst im Hintergrund, verändert nichts
scripts/soak_test.py report backups/soak/DATEI.jsonl
```

Zuvor den Stream starten. Kriterien stehen am Anfang des Skripts. Nach einem Serverneustart mit
`start --resume DATEI` fortsetzen; die Lücke bleibt im Bericht sichtbar.
