# Abnahmebericht

Stand 2026-12-26. Vier Stufen, die nicht gleichbedeutend sind:

- **implementiert**: Code und automatische Tests vorhanden
- **lokal**: am laufenden Stack in einem Linux-Container (x86-64, 4 Kerne) und in CI
  (x86-64 und ARM64) beobachtet
- **Oracle**: auf der vorhandenen Instanz geprüft
- **offen**: was noch fehlt

**Datenstream läuft seit 2026-12-26 auf der Oracle-Instanz. Es wurde keine Übertragung zu YouTube
gestartet.**

| Punkt | implementiert | lokal | Oracle | offen |
| --- | --- | --- | --- | --- |
| Bestandsaufnahme des Servers | – | – | ja, nur lesend | – |
| Deployment, Rückfall | ja | ja: Erstinstallation, Aktualisierung, abgebrochene Verbindung, defekter Stand mit Rückfall, Ablehnung fremder und zu alter Commits | ja: Erstinstallation in 5 Minuten, 11 Dienste gesund | Aktualisierung und Rückfall auf dem Server |
| HTTPS | ja | ja, mit internem Zertifikat auf `localhost` | ja: öffentliches Zertifikat, von außen geprüft; ohne Passwort 401 | erste Erneuerung des Zertifikats |
| Native ARM64-Unterstützung | ja | ja, CI auf ARM64: Produktions-Stack und zwei Streams | ja | – |
| Aktuelle echte Daten | ja | ja, beim MVP: 788 Stationen, 739 aktuelle Werte | ja: 693 Stationen, neuester Wert 5 Minuten alt | Historie wurde bei der Prüfung noch geladen |
| Sichtbares, lesbares Videobild | ja | ja: zwei Streams 1080p30 gleichzeitig, Aufnahmen geprüft | ja: lokaler Test, Standbild geprüft | längere Messung in 1080p30 |
| Start, Stop, Neustart, Anhalten | ja | ja, Browsertest | Start und Stop | Neustart und Anhalten auf dem Server |
| YouTube: verbinden, senden, live schalten, beenden | ja | ja, nur gegen den eigenen Simulator | nein | Google-Zugang, Freischaltung, Freigabe des Inhabers |
| Wiederanlauf nach Encoder- und Browserabsturz | ja | ja: 5 bis 10 s | nein | – |
| Wiederverbindung nach Verbindungsabbruch | ja | ja: 15 s, nachdem das Testziel wieder da war | nein | echter RTMPS-Eingang |
| Ausfall des Runners im Dauerbetrieb | ja | ja: Fortsetzung nach 10 s | nein | – |
| Bewusst gestoppter Stream bleibt gestoppt | ja | ja, nach hartem Ende des Runners | nein | – |
| Vollständiger Neustart | ja | Docker Engine neu gestartet: 11 Dienste nach 17 s bereit | nein | Neustart des Rechners |
| Datenbank und Webdienst neu gestartet | ja | ja, das Video lief weiter | nein | – |
| Sicherung und Restore | ja | ja: verschlüsselte Kopie, Rückholung, Einspielen in eigene Datenbank, Vergleich; Abweichung und falsches Passwort werden erkannt | ja: Sicherung mit Restore-Probe, nur auf dem Server | Object Storage oder anderes externes Ziel |
| Aufbewahrung mit Probelauf und Freigabe | ja | ja | nein | Freigabe durch den Inhaber |
| Störungsmeldungen | ja | Tests; keine echte Zustellung | nein | ntfy-Thema oder SMTP, externer Heartbeat |
| Betrieb ohne MacBook | ja | alle Teile laufen in Containern | läuft ohne offene SSH-Sitzung weiter | Neustart des Rechners |
| 24-Stunden-Dauerlauf | Mess- und Auswertungsskript | nur wenige Minuten erprobt | nein | **nicht durchgeführt** |

## Bestandsaufnahme der vorhandenen Instanz, 2026-12-26

- ARM64, `VM.Standard.A1.Flex`, Ubuntu 24.04, 33 GB Platz, Docker nicht installiert. Der Inhaber
  hat die Instanz am 2026-12-26 von 1 OCPU/6 GB auf **2 OCPU/12 GB** vergrößert; danach lesend
  kontrolliert: rund 10 GB Speicher verfügbar, alle vorhandenen Dienste liefen wieder.
- Auf dem Server laufen bereits Anwendungen anderer Projekte. Sie dürfen weder verändert noch
  beeinträchtigt werden. Die Ports 80 und 443 belegt deren Webserver, der mitgelieferte
  Caddy-Proxy kann dort also nicht starten.
- Die Größe entspricht dem gesamten kostenlosen ARM-Kontingent. Ob weitere Instanzen darauf
  laufen, zeigt nur die Oracle-Konsole.

## Inbetriebnahme auf der Instanz, 2026-12-26

Einrichtung nach [DEPLOYMENT_SHARED.md](DEPLOYMENT_SHARED.md), Stand `c8ab7a5`. Die anderen
Anwendungen, deren Webserver und Datenbank liefen mit unveränderten Prozessen durch; während des
Builds und der Teststreams antworteten sie ohne Ausfall.

Je 60 Sekunden lokaler Test, erlaubt sind 1,5 Kerne:

| Messung | 1080p30 | 720p30 |
| --- | --- | --- |
| Bilder je Sekunde, Median / Minimum | 30 / 25,1 | 30 / 30 |
| Verworfene Bilder | 7 | 3 |
| CPU, Median (100 % ist ein Kern) | 109 % | 51 % |
| Arbeitsspeicher | 1,1 GB | 0,8 GB |

Währenddessen lud der Server noch die Historie. **720p30 ist nach dieser Messung das sichere
Profil für den Anfang.** 1080p30 bleibt das Ziel und wird nach dem Laden der Historie länger
gemessen.

## Ausgeführte Störungstests, 2026-12-26

Demo-Stack mit zwei lokalen Streams 1080p30:

| Eingriff | Beobachtung |
| --- | --- |
| FFmpeg mit SIGKILL beendet | Neustart nach 5 s, volle Bildrate, der andere Stream unbeeinflusst |
| Chromium mit SIGKILL beendet | Neustart nach 9 s |
| Testziel 6 s gestoppt | beide erkennen den Abbruch und senden nach weiteren 15 s wieder |
| einen Stream gestoppt, dann Runner-Container mit SIGKILL beendet | Dauerbetrieb nach 10 s fortgesetzt, gestoppter Stream blieb gestoppt |
| Datenbank und Webdienst neu gestartet | Video ohne Neustart weitergelaufen |

Auf zwei Kerne begrenzt lief **ein** 1080p30-Stream stabil. Zwei zugleich erreichten dort die
volle Bildrate nicht zuverlässig.

Betrieb neben einer fremden nginx-Seite, CI auf Ubuntu 24.04 ARM64 (Job `shared-host`): eigener
Benutzer ohne sudo, Docker ohne Root-Rechte, Firewall und nginx-Prozess unverändert, ein
1080p30-Stream innerhalb von 1,5 Kernen mit 30 Bildern/s (76 % eines Kerns, 1,04 GB). Der Prozessor
des Runners ist nicht der des Zielservers; dort wird neu gemessen.

## Abweichungen vom Auftrag

- Zielprofil 1080p30 fiel auf dem Server in einer Minute einmal auf 25 Bilder je Sekunde. Bis zu
  einer längeren Messung wird 720p30 empfohlen.
- Der Aufnahmetest nutzt RTMP zu einem lokalen Ziel, nicht RTMPS zu YouTube.
- Always-Free-Kontingente der eigenen Tenancy sind ohne Zugang nicht überprüft.

## Einmalige Schritte des Inhabers

1. Einrichtung nach [DEPLOYMENT_SHARED.md](DEPLOYMENT_SHARED.md) mit sudo ausführen.
2. Domain oder Subdomain auf die Instanz zeigen lassen. Die Ports 80 und 443 sind schon offen.
3. Google-Projekt und OAuth-Client anlegen, siehe [STREAMING.md](STREAMING.md).
4. Freischaltung für Livestreams abwarten.
5. Externes Sicherungsziel und Benachrichtigung wählen, siehe [OPERATIONS.md](OPERATIONS.md).
6. Für automatisches Deployment die GitHub-Umgebung `production` einrichten, siehe
   [DEPLOYMENT_UBUNTU.md](DEPLOYMENT_UBUNTU.md).
7. Den ersten privaten oder nicht gelisteten Test freigeben; den ersten öffentlichen Start
   gesondert.
