# Deployment neben anderen Anwendungen

Für einen Ubuntu-Server, auf dem bereits andere Anwendungen hinter einem nginx laufen. Für einen
eigenen Server gilt [DEPLOYMENT_UBUNTU.md](DEPLOYMENT_UBUNTU.md).

Status 2026-12-26: Der CI-Job `shared-host` spielt beide Zugangsarten auf Ubuntu 24.04 ARM64 mit einer
fremden nginx-Seite durch. Auf der Oracle-Instanz ist der Weg mit Domain eingerichtet, siehe
[ACCEPTANCE.md](ACCEPTANCE.md).

## Was die anderen Anwendungen schützt

| Risiko | Umsetzung |
| --- | --- |
| Datenstream verbraucht CPU oder Speicher | Obergrenze für den ganzen Benutzer, auch für Builds: drei Viertel der Kerne, zwei Drittel des Speichers, niedriger Vorrang |
| Zugriff auf fremde Dateien und Dienste | eigener Benutzer `datenstream` ohne sudo; [Docker ohne Root-Rechte](https://docs.docker.com/engine/security/rootless/); einzelne Ordner lassen sich nur für ihn sperren |
| Geänderte Firewall | der Docker-Systemdienst ist vor der Installation gesperrt, es entstehen keine Regeln |
| Neustart fremder Dienste durch die Paketinstallation | automatische Neustarts sind abgeschaltet; müsste ein vorhandenes Paket geändert werden, bricht das Skript vorher ab |
| Defekte nginx-Konfiguration | nur eine eigene Datei; bei jedem Fehler oder Abbruch stellt das Skript den vorherigen Zustand wieder her |
| Falsche Standardseite | die eigene Datei wird als letzte geladen |
| Fremde Besucher | zusätzliche Passwortabfrage vor der ganzen Webseite, dahinter die Anmeldung von Datenstream |
| Offene Ports | Datenstream lauscht nur auf `127.0.0.1:8090` |

Gemeinsam genutzt bleiben Festplatte, Netzanschluss und Kernel. Die Bildrate eines Streams kann
sinken, wenn die anderen Anwendungen ihre Kerne selbst brauchen; das ist so gewollt.

## 1. Prüfen und Konto anlegen

Auf dem Server mit einem Konto, das sudo darf. Das Skript vorher lesen:

```bash
curl -fsSLO https://raw.githubusercontent.com/maikksmt/Datenstream/main/scripts/setup_shared_host.sh
less setup_shared_host.sh
sudo sh setup_shared_host.sh pruefen
sudo sh setup_shared_host.sh konto 'ssh-ed25519 AAAA… mein-rechner'
```

Angegeben wird der **öffentliche** Schlüssel (Datei mit der Endung `.pub`), am besten ein eigener
nur für Datenstream. Danach funktioniert `ssh datenstream@SERVER`, sofern die SSH-Einstellungen
des Servers die Anmeldung nicht auf bestimmte Konten beschränken.

Sind Dateien einer anderen Anwendung für alle Benutzer lesbar, deren Ordner hinter dem Schlüssel
angeben, zum Beispiel `konto 'ssh-ed25519 AAAA…' /home/andere-anwendung`. Der Ordner erhält einen
Zugriffseintrag, der nur `datenstream` aussperrt; für alle anderen ändert sich nichts. Das schützt
vor Versehen und gewöhnlichem Zugriff. Wer das Konto ganz übernimmt, kann die Sperre über die
Unterbenutzer der Container umgehen. Dicht ist es erst, wenn die Dateien nicht mehr für alle
lesbar sind.

Bricht das Skript ab, weil vorhandene Pakete geändert werden müssten: **nicht** einfach `apt upgrade`
ausführen, das kann nginx und die Datenbank der anderen Anwendungen neu starten. Zurückgeblieben
sind dann nur die Docker-Paketquelle und die Sperre des Docker-Systemdienstes; beide stören nicht.

## 2. Datenstream starten

Als Benutzer `datenstream`:

```bash
git clone https://github.com/maikksmt/Datenstream.git && cd Datenstream
```

**Mit Domain:**

```bash
scripts/init-env.sh .env infrastructure/production.env.example
nano .env          # PUBLIC_HOST, TLS_EMAIL, RELEASE=erster-start und die Zeilen unten
```

```
COMPOSE_FILE=compose.yaml:compose.production.yaml:compose.shared.yaml
RECORDINGS_MAX_GB=3
```

**Ohne Domain** genügt `scripts/init-tunnel.sh`. Datenstream ist dann nur über einen SSH-Tunnel
erreichbar: auf dem eigenen Rechner `ssh -N -L 8090:127.0.0.1:8090 datenstream@SERVER` offen
lassen und `https://localhost:8090` öffnen. Der Browser warnt vor dem selbst erzeugten
Zertifikat; es gilt nur für `localhost`.

Danach in beiden Fällen:

```bash
scripts/deploy.sh
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py set_control_account NAME --role Administrator
```

## 3. Webseite einschalten

Nur mit Domain. Sie muss schon auf den Server zeigen. Mit sudo:

```bash
sudo sh setup_shared_host.sh webseite datenstream.example.org name@example.org
```

Das holt ein eigenes Zertifikat, prüft die gesamte Konfiguration und lädt nginx neu, ohne
bestehende Verbindungen zu trennen. Vor der ganzen Seite steht eine zusätzliche Passwortabfrage.
Benutzer und Passwort zeigt das Skript **einmal** an. Ohne Passwort antworten nur
`/health/ready/` für die Überwachung von außen und, sofern eingerichtet, die drei
[öffentlichen Seiten](STREAMING.md#youtube-einmalig-einrichten) für die YouTube-Verbindung.

Sind die vorhandenen Seiten an eine bestimmte Adresse gebunden, gehören `HTTPS_LISTEN=IP:443` und
`HTTP_LISTEN=IP:80` vor den Befehl (`sudo HTTPS_LISTEN=… sh …`). Ist Port 8090 belegt, dort und in
`.env` `SHARED_PORT` setzen.

Konten, Sicherung, Aktualisierung und GitHub Actions funktionieren wie in
[DEPLOYMENT_UBUNTU.md](DEPLOYMENT_UBUNTU.md). `export COMPOSE_FILE=…` entfällt hier, der Wert kommt
aus `.env`. Der Schlüssel für GitHub Actions gehört in die `authorized_keys` von `datenstream`,
nie in die eines anderen Kontos.

Nach einem Neustart des Servers startet Docker für `datenstream` von selbst.

## Obergrenzen ansehen und ändern

```bash
systemctl show "user-$(id -u datenstream).slice" -p CPUQuotaPerSecUSec -p MemoryMax -p MemoryCurrent
```

Die Werte stehen in `/etc/systemd/system/user-UID.slice.d/50-datenstream.conf`. Eigene Werte in
eine Datei `60-eigene.conf` daneben schreiben, danach `sudo systemctl daemon-reload`; die 50er-Datei
überschreibt jeder Aufruf von `konto`. Nach einer Änderung der Kernzahl `konto` wiederholen.

Das Zertifikat für den SSH-Tunnel gilt 397 Tage. Erneuern: `secrets/tls` löschen,
`scripts/init-tunnel.sh` ausführen, `docker compose restart proxy`.

## Wieder entfernen

Vorher Daten sichern. `userdel` löscht alle Daten von Datenstream.

```bash
sudo rm /etc/nginx/sites-enabled/zz-datenstream.conf && sudo nginx -t && sudo systemctl reload nginx
sudo certbot delete --cert-name datenstream.example.org
sudo setfacl -n -x u:datenstream /home/andere-anwendung   # je gesperrtem Ordner, vor userdel
sudo rm -rf /etc/nginx/sites-available/zz-datenstream.conf /etc/nginx/datenstream.htpasswd /var/www/datenstream-acme
uid=$(id -u datenstream)
sudo loginctl disable-linger datenstream && sudo systemctl stop "user@$uid.service"
sudo userdel --remove datenstream
sudo rm -r "/etc/systemd/system/user-$uid.slice.d" "/etc/systemd/system/user@$uid.service.d"
sudo systemctl daemon-reload
```

Die Docker-Pakete und ihre Paketquelle bleiben installiert, der Systemdienst bleibt gesperrt.
