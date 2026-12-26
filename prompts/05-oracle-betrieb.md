# Betrieb auf der Oracle-Cloud-Instanz

Auftrag des Inhabers vom 26. Dezember 2026, Wortlaut unverändert. Ergänzt
[04-control-center.md](04-control-center.md).

```text
Arbeite am bestehenden Repository maikksmt/Datenstream weiter.

ZIEL

Eine Oracle-Cloud-Always-Free-Instanz ist bereits vorhanden und soll
verwendet werden.

DatenStream soll vollständig auf dieser Instanz laufen:
Datenabrufe, Datenbank, Webanwendung, Admin-Dashboard, Browser-Rendering,
Video-Encoding, YouTube-Anbindung und Betriebsüberwachung.

Mein MacBook darf im laufenden Betrieb ausgeschaltet sein.
Es darf keine Abhängigkeit von lokalem OBS, einer offenen SSH-Sitzung,
einem lokalen Browser oder meinem Heimnetz bestehen.

Dies ist ein ausdrücklicher Auftrag zum Ausbau über den bisherigen
MVP-Umfang hinaus. Die bisherigen Hinweise „Streaming nicht Teil des
MVP“ sind keine Einschränkung dieses neuen Auftrags.

Arbeite innerhalb dieses Auftrags möglichst selbstständig.
Beende die Umsetzung nicht bereits nach einem Plan, einer Dokumentation
oder grünen Unit-Tests.

1. BESTAND UND SERVER PRÜFEN

Lies zuerst AGENTS.md, CLAUDE.md, den aktuellen Projektcode,
Compose-Dateien, Dockerfile, Lockfiles und Betriebsdokumentation.
Berücksichtige bestehende Änderungen und überschreibe keine fremde Arbeit.

Prüfe mit vorhandenem autorisiertem Serverzugang zunächst lesend:
- Betriebssystem und CPU-Architektur;
- tatsächlich zugewiesene CPU, RAM und freien Speicher;
- bestehende Dienste, belegte Ports und vorhandene Projektdaten;
- Docker/Compose, Netzwerkkonfiguration und verfügbare Berechtigungen.

Unterstelle weder Ubuntu noch ARM64 noch eine bestimmte Instanzgröße.

Nutze offizielle Dokumentationen passend zu den tatsächlich verwendeten
Versionen. Prüfe Image-Tags, Digests und Architekturunterstützung.

Lege keine kostenpflichtigen Ressourcen an und ändere weder Tarif
noch Instanzgröße ohne meine ausdrückliche Zustimmung.
Prüfe verfügbare Always-Free-Kontingente, soweit Zugriff darauf besteht.
Kennzeichne nicht überprüfbare Kontingente ausdrücklich.

2. ANWENDUNG PRODUKTIONSFÄHIG DEPLOYEN

Verwende und erweitere die bestehende Architektur.

Stelle native Unterstützung für die erkannte Serverarchitektur sicher.
Löse gegebenenfalls die PostGIS-ARM64-Abhängigkeit reproduzierbar.
Keine x86-Emulation als Dauerbetriebslösung und kein unbegründeter
Wechsel der PostgreSQL-Hauptversion.

Erhalte vorhandene Daten. Sichere sie vor relevanten Änderungen.
Richte persistente Volumes, HTTPS und einen sicheren Adminzugang ein.
Veröffentliche keine Datenbank-, Redis- oder internen Steuerungsports.

Das Deployment muss wiederholbar sein und auch nach einem vollständigen
Serverneustart funktionieren. Dienste müssen vorübergehend nicht
verfügbare Abhängigkeiten selbstständig erneut verbinden können.

3. SERVERSEITIGEN STREAMING-DIENST IMPLEMENTIEREN

Implementiere eine echte Rendering- und Encoding-Kette.

Bevorzugter Ausgangspunkt:
Chromium auf einem virtuellen Bildschirm, Bildschirmaufnahme mit
FFmpeg, H.264-Video und bei Bedarf eine erzeugte stille AAC-Tonspur,
Übertragung per RTMPS.

Die vorhandene Streamansicht soll tatsächlich gerendert werden.
Eine HTML-URL darf nicht als angebliche Videoquelle an FFmpeg
übergeben werden.

Browser und Encoder dürfen nicht als dauerhaft blockierende Aufgabe
im normalen Datenimport-Worker laufen.

Prüfe die tatsächliche Leistungsfähigkeit mit einem Stream.
Zielprofil ist 1080p bei 30 fps. Prüfe zusätzlich ein sparsameres
720p-Profil. Wähle anhand gemessener Stabilität und Lesbarkeit;
dokumentiere jede Abweichung vom Zielprofil.

Verwende Encoder-Einstellungen nach aktueller offizieller
YouTube-Dokumentation. Gehe nicht von vorhandener GPU-Beschleunigung aus.

Die Architektur soll mehrere Streamkonfigurationen verwalten können.
Aktiviere zusätzliche parallele Encoder aber nur innerhalb nachgewiesener
CPU-, RAM- und Übertragungskapazität.

4. ZENTRALES ADMIN-DASHBOARD UMSETZEN

Ergänze eine geschützte Betriebsübersicht für alle implementierten
Datenmodule und Livestreams.

Benötigt werden:
- Vorschau, Datenquelle und Alter der letzten Messwerte;
- gewünschter Betriebszustand und tatsächlich gemessener Zustand;
- Start, Stop und Neustart des Encoders;
- gesondertes endgültiges Beenden einer YouTube-Übertragung;
- Auflösung, Bildrate, Bitrate und weitere sinnvolle Streameinstellungen;
- YouTube-Übertragungs-ID, Link, Empfangsstatus und Fehlermeldungen;
- CPU, RAM, Festplattenbelegung, Laufzeit und Neustartzähler;
- Backupstatus und bereinigte Betriebsprotokolle.

Kennzeichne Messwerte, Schätzungen und nicht verfügbare Angaben korrekt.
Zeige niemals nur deshalb „Live“, weil ein Prozess existiert.

Nutze Rechteprüfung, CSRF-Schutz und ein Änderungsprotokoll.
Keine frei ausführbaren Shellbefehle im Dashboard.
Binde den Docker-Socket nicht in die öffentlich erreichbare Webanwendung ein.
Beschränke Renderer auf freigegebene interne Dashboard-Routen.

5. YOUTUBE-AUTOMATISIERUNG IMPLEMENTIEREN

Verwende die offiziellen YouTube-Schnittstellen.

Trenne Encoder-Verbindung, liveStream und liveBroadcast sauber.
Implementiere Zuordnung, Start, Statusabfrage und bewusstes Beenden
mit sicher gespeicherter OAuth-Autorisierung.

Speichere IDs und den gewünschten Betriebszustand dauerhaft.
Verhindere doppelte Encoder und doppelte Übertragungen bei Neustarts
oder mehrfach ausgelösten Aktionen.

Unterscheide vorübergehende Verbindungsabbrüche von endgültig
beendeten Übertragungen. Erstelle Ersatzübertragungen nur nach einer
explizit konfigurierten Wiederanlaufregel.

Ein manueller Stopp muss auch nach einem Serverneustart erhalten bleiben.
Ein zuvor bewusst aktivierter Dauerbetrieb soll sich automatisch erholen.

Berücksichtige API-Quoten, Token-Erneuerung, entzogenes Einverständnis
und mögliche Kanalbeschränkungen. Vermeide eine nur sieben Tage
funktionierende OAuth-Testkonfiguration.

Teste zunächst privat oder nicht gelistet.
Der erste öffentliche Start benötigt meine ausdrückliche Freigabe.
Danach darf der freigegebene Dauerbetrieb ohne wiederholte Rückfragen laufen.

6. AUSFÄLLE ERKENNEN UND BEHANDELN

Überwache getrennt:
- Aktualität der Quelldaten;
- Erreichbarkeit der Anwendung;
- Lebenszeichen und Rendering-Fortschritt des Browsers;
- tatsächlichen Bild- und Encoding-Fortschritt;
- Verbindung und Empfangszustand bei YouTube.

Unveränderte Messwerte sind nicht automatisch ein eingefrorenes Bild.
Nutze geeignete technische Lebenszeichen.

Implementiere begrenzte Wiederholungen mit zunehmenden Wartezeiten
und klarer Zuständigkeit für Neustarts, keine konkurrierenden
Neustartmechanismen und keine endlosen Neustartschleifen.

Zeige veraltete oder fehlende Daten wahrheitsgemäß an.
Schalte niemals unbemerkt auf Demo-Daten um.

Richte eine externe Erreichbarkeitsüberwachung und einen verfügbaren
Benachrichtigungskanal ein. Falls Zugangsdaten dafür fehlen, liefere
die Integration fertig vorbereitet und benenne den verbleibenden Schritt.

7. DATEN, BACKUPS UND GEHEIMNISSE ABSICHERN

Implementiere konfigurierbare Aufbewahrung, Speicherwarnungen,
Logrotation und automatische Backups außerhalb der Instanz.

Lösche bestehende Messdaten nicht ohne festgelegte Aufbewahrungsregel.
Ermögliche eine Vorschau der Bereinigung vor ihrer Aktivierung.

Prüfe einen Restore in einer separaten Testdatenbank.
Ein Backup gilt nicht allein deshalb als geprüft, weil eine Datei existiert.

Keine Streamschlüssel, privaten SSH-Schlüssel, OAuth-Tokens oder
Passwörter im Repository, in Screenshots oder in Protokollen.
Geheimnisse geschützt auf dem Server beziehungsweise über geeignete
Secret-Dateien bereitstellen und in der Oberfläche maskieren.

8. ABNAHME UND ÜBERGABE

Prüfe auf der tatsächlichen Oracle-Instanz:
- Deployment und HTTPS;
- aktuelle echte Daten;
- sichtbares, lesbares Videobild;
- privaten beziehungsweise nicht gelisteten YouTube-Test;
- Wiederanlauf nach Browser- und Encoderabsturz;
- Wiederverbindung nach einem vorübergehenden Verbindungsfehler;
- vollständigen Serverneustart;
- Erhalt eines bewusst gestoppten Streams;
- Backup und Restore;
- Betrieb ohne offene Verbindung zu meinem MacBook.

Führe Störungstests nur an den eigenen Diensten durch.
Vermeide dabei einen Verlust des administrativen Serverzugangs.

Ergänze einen auswertbaren 24-Stunden-Dauerlauftest mit Ressourcen-,
Fehler- und Wiederanlaufprotokoll. Melde ihn erst als bestanden,
wenn die tatsächliche Laufzeit und die Ergebnisse vorliegen.

Liefere Code, Tests, Deployment, Betriebsanleitung und einen belegten
Abnahmebericht. Unterscheide ausdrücklich:
implementiert, lokal getestet, auf Oracle getestet und noch offen.

Falls Zugänge fehlen, erledige alle davon unabhängigen Arbeiten weiter.
Fasse unvermeidbare Mitwirkungsschritte für mich gebündelt zusammen.
Behaupte niemals, ein Deployment oder Livestream sei erfolgt,
wenn das nicht tatsächlich überprüft wurde.
```
