# Datenstream: autonomer Ausbau zum vollständigen Control Center

## Verbindlicher Folgeauftrag für Claude Code

Du arbeitest im vorhandenen Repository `maikksmt/Datenstream`. Entwickle die bestehende Anwendung zu einer vollständig verbundenen, lokal ausführbaren und für Ubuntu vorbereiteten Datenstream-Betriebsplattform weiter. Liefere funktionierenden Code, Migrationen, Tests und Betriebsnachweise, nicht nur Architektur, Mockups oder eine weitere Aufgabenliste.

Die bereits implementierte PEGELONLINE-Anwendung ist die Grundlage. Dieser Auftrag erweitert ausdrücklich den früheren MVP-Umfang um ein geschütztes Betreiber-Dashboard, Konfiguration, Datenaufbewahrung, einen echten Renderer/Encoder und die YouTube-Steuerung. Die bisherigen Sicherheitsregeln bleiben bestehen; das frühere „Streaming ist nicht Teil des MVP“ ist für die IMPLEMENTIERUNG durch diesen Folgeauftrag ersetzt. Eine tatsächliche Veröffentlichung auf YouTube oder ein Deployment auf fremde Infrastruktur wird dadurch nicht autorisiert.

Zuletzt extern geprüfter Ausgangsstand: `main` bei `5dbeaebc26354c534bfe75ba1143f723889f5b30`, PR #4 gemergt. Prüfe den aktuellen Remote-Stand erneut; verwende einen inzwischen neueren Stand statt blind diesen Commit auszuchecken. Überschreibe keine fremden Änderungen und beginne kein neues Projekt neben der vorhandenen Anwendung.

## 1. Arbeitsweise und Autonomie

Lies zuerst `CLAUDE.md`, `AGENTS.md`, `docs/PROGRESS.md`, die Architektur, den ursprünglichen MVP-Auftrag, Sicherheitsregeln und den betroffenen Projektcode. Prüfe installierte Versionen, Lockfiles, Migrationen, CI und tatsächliche Laufzeitmöglichkeiten. Konsultiere die offiziellen Dokumentationen der verwendeten Versionen. Frühere Chatangaben oder erfolgreiche Einzeltests ersetzen keine Kompatibilitätsprüfung.

Arbeite vom aktuellen `main` auf einem erlaubten Feature-/Integrationsbranch. Erstelle kleine, nachvollziehbare Commits und einen laufend aktualisierten Integrations-PR gegen `main`. Du darfst Änderungen committen und auf diesen Branch pushen, soweit die vorhandenen Werkzeugfreigaben es erlauben. Kein Force-Push, kein Umgehen von Branchschutz, kein eigenständiges Merge in `main`. Ein offener PR ist kein Grund, die übrige Implementierung zu unterbrechen.

Triff gewöhnliche technische Entscheidungen selbst. Frage nicht nach Dateinamen, Farben, Bibliotheken für Standardaufgaben, vorgeschlagenen Aufbewahrungsfristen oder der Erlaubnis, offene Dependency-Updates zu prüfen. Dokumentiere wesentliche Entscheidungen knapp als ADR. Nutze bestehende Skills; ergänze bei tatsächlichem Bedarf gezielt Skills für Streaming, YouTube, Betreiberoberfläche und Retention. Keine ungeprüften Plugins, kein pauschales `bypassPermissions`.

Arbeite sequenziell an vertikalen, testbaren Funktionsabschnitten. Delegiere unabhängige Aufgaben an Subagents, aber vermeide gleichzeitige Änderungen an denselben Migrationen, Lockfiles oder Verträgen. Plane unabhängige Code- und Sicherheitsreviews ein. Arbeite nach einem kurzen Plan unmittelbar am Code weiter und nicht nach jedem Meilenstein nur bis zur nächsten Rückfrage.

Nur tatsächlich unverzichtbare Eingriffe des Inhabers bleiben offen: Kontoautorisierung, fehlende Berechtigungen, Zugangsdaten, kostenpflichtige Ressourcen, rechtlich erhebliche Lizenzentscheidungen, produktive Infrastruktur, irreversible Eingriffe in vorhandene Nutzdaten sowie Freigaben echter externer Veröffentlichungen. Sammle solche Punkte mit konkreten UI-Schritten in einer Übergabecheckliste. Implementiere und teste alle davon unabhängigen Teile trotzdem vollständig.

Während der Entwicklung keine echte YouTube-Sendung anlegen, verändern, starten oder beenden, auch keine private Testsendung, ohne gesonderte Freigabe. Verwende für Tests lokale Videoziele und einen klar gekennzeichneten YouTube-Testadapter. Ein später autorisierter Betreiber muss dieselben Funktionen über die echte Integration bedienen können.

## 2. Bestehende Anwendung erhalten und sinnvoll erweitern

Erhalte Django/DRF, PostgreSQL/PostGIS, Celery/Redis, React/TypeScript, MapLibre, ECharts, die vorhandenen Compose-Varianten und den bestehenden PEGELONLINE-Import. Keine unnötige Neuentwicklung, kein Microservice-Neustart, kein Wechsel zu SQLite als Ersatz für nicht verfügbare PostGIS-Tests.

Prüfe insbesondere:

- `backend/config/urls.py` und bestehende API-/Admin-Berechtigungen;
- `backend/apps/dashboards/models.py`: Die heutige DashboardConfiguration enthält PEGELONLINE-spezifische Stations-IDs. Trenne gemeinsame Profilkonfiguration und validierte fachmodulspezifische Einstellungen, ohne bestehende Konfigurationen zu verlieren;
- `backend/apps/hydrology/models.py`: Messwerte, Korrekturen, Zeitreihencursor, Referenzwerte und Lücken dürfen durch Retention und Migrationen nicht inkonsistent werden;
- `docs/STREAMING.md`: Die bisherige Browseransicht ist noch keine automatisierte Streaming-Pipeline;
- die dokumentierte Django-/PostGIS-Kompatibilitätsabweichung. Prüfe den aktuellen offiziellen Support, entscheide begründet und sichere den Migrationsweg ab. Kein blindes Downgrade eines Images gegen ein vorhandenes Datenvolume;
- veraltete Fortschrittseinträge, die einen inzwischen gemergten PR noch als offen behandeln.

Behalte den öffentlichen Pegelmonitor, die Streamansicht und die Trennung von Echt- und Demodaten bei. Teile gemeinsame Komponenten, aber trenne öffentliches Daten-Dashboard und geschützte Betreiberoberfläche eindeutig. Adminseiten, Fehlermeldungen mit Secrets oder Loginmasken dürfen nie im ausgesendeten Video landen.

## 3. Produktumfang: zentrale Betreiberoberfläche

Implementiere ein eigenes, deutschsprachiges Control Center, beispielsweise unter `/control/`. Django Admin bleibt als technisches Verwaltungswerkzeug erhalten, ist aber nicht allein die geforderte Betreiberoberfläche.

Die Bedienoberfläche muss auf Desktop und iPhone benutzbar sein. Verwende das bestehende visuelle Design weiter. Die Videoansicht bleibt eine eigene, nicht interaktive 16:9-Oberfläche.

### Übersicht

Zeige alle wirklich implementierten und konfigurierten Streamprofile mit Titel, Fachmodul, Datenquelle, Preview, Sollzustand, beobachtetem Zustand, Kanal/Ziel, Datenalter, letzter erfolgreicher Datenübernahme, Laufzeit, letzten Fehlern und verfügbaren Aktionen.

Ergänze echte Gesamtkennzahlen: konfigurierte/aktive/gestörte Streams, Stations- und Messwertzahlen, Imports, Datenbankgröße, Wachstum, Speicherplatz, Jobzustand, Runnerkapazität, CPU/RAM und Prozesszustände, soweit tatsächlich messbar. Host- und Containerwerte nicht verwechseln. Fehlende Messbarkeit bedeutet „nicht verfügbar“, nicht null oder erfundene Werte.

Trenne sichtbar: Frontend-Polling, Datenquellenabruf, Alter der Messwerte, Worker/Beat, Renderer, Encoder, YouTube-Ingest und YouTube-Broadcast. Eine erfolgreiche REST-Antwort oder ein laufender FFmpeg-Prozess darf keinen grünen Gesamtzustand oder „LIVE“ vortäuschen.

### Streamprofile

Profile erstellen, duplizieren, bearbeiten, deaktivieren und sicher archivieren. Jedes Profil hat ein eigenes Dashboard-Rendering, eine eigene Konfiguration und unabhängige Sendesitzungen. Ein Fachmodul kann mehrere Profile liefern, etwa Deutschland und Rhein, ohne neue Datenimporte je Profil zu duplizieren.

Konfiguriere unter anderem Namen, Beschreibung, fachliche Auswahl, Stationsfilter, Kartenbereich, Fokusreihenfolge, Rotation, Rankings, Quellenhinweise, Layout, Zeitzone, Anzeigeoptionen, Auflösung, Bildrate, Encoderprofil, Streamingziel, YouTube-Metadaten, Sichtbarkeit, Zeitplan, Wartungsbild und Wiederanlaufregeln. Benutze validierte Formulare und sinnvolle Grenzen statt freier Shellparameter oder eines ungeprüften JSON-Editors.

Globale Defaults dürfen pro Profil gezielt überschrieben werden. Konfigurationen sind versioniert, validiert und auditierbar. Zeige an, ob eine Änderung sofort wirksam wird, einen Renderer-Neustart oder eine neue Sendung erfordert. Halte die tatsächlich verwendete Konfigurationsversion je Sendesitzung fest. Rücknahme einer Einstellung darf keine bereits abgeschlossene externe Aktion „rückgängig“ behaupten.

### Datenquellen und Betrieb

Zeige Datenquellenstatus, Importhistorie, Dauer, Fehler, nächstes geplantes Intervall, Abrufbudget, laufende Jobs, Abgleichcursor, Datenlücken und Frischegrenzen. Erlaube berechtigten Betreibern begrenzte manuelle Synchronisation, Job-Neuversuche und Datenquellenpause; öffentliche Endpunkte bleiben lesend.

Pause eines Imports, Pause der Stationsrotation, Wartungsbild und Stoppen einer Sendung sind unterschiedliche Aktionen. Zeige ihre Konsequenzen vor dem Ausführen verständlich an.

Implementiere einen Einrichtungsassistenten und eine Bereitschaftscheckliste: Admin vorhanden, Quellen erreichbar, Daten aktuell, Datenbank/Broker verfügbar, Runner verbunden, lokaler Videotest bestanden, Google-Anbindung vorhanden oder bewusst nicht konfiguriert.

## 4. Berechtigungen und Konfigurationssicherheit

Nutze Django-Authentifizierung und ein durchgängiges Berechtigungskonzept. Mindestrollen: Administrator, Operator und Viewer. Viewer sehen Status, aber dürfen nicht konfigurieren, senden oder Secrets lesen. Operatoren erhalten explizite Rechte je Aktion und gegebenenfalls je Profil. Teste serverseitige Berechtigungen; versteckte Buttons sind kein Schutz.

Authentifizierte Schreib-API getrennt von öffentlichen Lesedaten. Implementiere Session-/CSRF-Schutz, sichere Cookies, Login-Rate-Limits, geeignete Produktions-HTTPS- und Proxy-Einstellungen sowie erneute Bestätigung besonders wirksamer Aktionen. Keine zustandsändernden GET-Aufrufe.

Konfigurationsimport/-export darf keine Tokens, Passwörter oder Streamschlüssel exportieren. Validierung umfasst Pfade, Ziel-URLs, Redirects, Uploads und Dateiformate. Keine beliebigen internen oder externen Webseiten als Rendererziel; nutze erlaubte eigene Dashboardrouten. Verhindere SSRF, Shellinjection, offene Redirects und Zugriff auf Cloud-Metadaten.

Protokolliere Benutzer, Aktion, Zeit, Ergebnis und nichtgeheime Konfigurationsänderungen. Beschreibe Auditprotokolle nicht als manipulationssicher, solange sie das technisch nicht sind. Zugriffe, Aufbewahrung und Exporte müssen geregelt sein.

## 5. Modularität und Datenmodell

Trenne fachliches Daten-Dashboard, Streamprofil, konkrete Sendesitzung, externes Konto, externen Broadcast und lokalen Render-/Encoderprozess. Erweiterungen für Wetter oder Energie müssen möglich sein, ohne die Streamsteuerung umzuschreiben.

Nutze einen kleinen, expliziten Modul-/Adaptervertrag: Modulkennung, Konfigurationsschema, Preview-/Streamroute, Quellen, Lizenzhinweise und Bereitschaftsprüfung. Neue Module werden als geprüfter Projektcode hinzugefügt, nicht durch das Hochladen ausführbarer Plugins in die Adminoberfläche.

Erweitere bestehende Modelle migrationssicher um passende Konzepte, etwa StreamProfile, StreamRun, StreamingTarget, YouTubeConnection, StreamOperation, RunnerHeartbeat, ConfigurationRevision, RetentionPolicy und AuditEvent. Dies sind Orientierungspunkte, keine Pflicht zu exakt diesen Namen oder unnötigen Tabellen.

Für V1 ist PEGELONLINE das einzige verpflichtende Fachmodul. Implementiere mindestens zwei unabhängig konfigurierbare Pegelprofile und teste zwei parallele lokale Ausgaben. Zeige zukünftige Themen nicht als funktionsfähige Streams an. Ein minimales Testmodul darf den Erweiterungsvertrag prüfen, muss aber klar als Test gekennzeichnet bleiben.

## 6. Echte Browser-zu-Video-Pipeline

Baue einen separaten, überwachten Streaming-Runner. Bevorzugte einfache Ausgangslösung: Chromium in isolierter virtueller Anzeige plus FFmpeg-Capture und Encoding. Eine andere Lösung ist erlaubt, wenn sie begründet, unter Ubuntu betreibbar und tatsächlich getestet ist.

FFmpeg rendert keine HTML-Seite durch `ffmpeg -i <Dashboard-URL>`. Der Runner muss die echte Browseroberfläche einschließlich WebGL-Karte, Diagramm, Schriftarten und Animationen aufnehmen. Verifiziere, dass die Karte auch in der vorgesehenen Container-/Software-Rendering-Umgebung sichtbar ist.

Ausgangsprofil: 1920×1080, 30 fps, kompatibles H.264/AAC-Profil und RTMPS für YouTube. Prüfe konkrete Bitrate, Keyframeabstand, Audio- und Containerparameter anhand offizieller aktueller Dokumentation und der tatsächlich installierten FFmpeg-Version. Bei fehlendem Audio darf ein dokumentierter stummer Audiotrack verwendet werden. Keine ungeklärte Musik oder fremde Medien hinzufügen.

Django nimmt Steuerbefehle an, betreibt aber keine unbeaufsichtigten Langzeitprozesse im Webworker. Celery darf Steuer-/Abgleichaufgaben übernehmen; der Encoder benötigt einen dauerhaften, überwachten Prozesslebenszyklus außerhalb eines endlosen Webrequests oder blockierten Importworkers.

Isoliere Browser und Encoder, führe sie möglichst ohne Root aus und begrenze Ressourcen. Kein privilegierter Container und kein Docker-Socket im öffentlich erreichbaren Django-Dienst. Ein Docker-API-Zugriff ist keine Standardvoraussetzung. Der Runner verwendet ausschließlich strukturierte, validierte Befehle und eine minimal berechtigte interne Verbindung. Geheimnisse dürfen nicht in UI, API-Antworten, Logs, Testartefakten oder Browser-URLs erscheinen. Beschreibe unvermeidbare privilegierte Einsichtsmöglichkeiten des Hostadministrators ehrlich.

Implementiere Prozessgruppen, Timeouts, Heartbeats, Ausstiegsbehandlung, Aufräumen verwaister Prozesse, begrenzte Wiederholungen und Ressourcenmessung. Starten mehrere Runner, darf je Profil nur eine gültige aktive Ausführung entstehen. Nutze persistente Sperren/Leases und eine Generation oder gleichwertige Fencing-Strategie.

Plane zunächst konfigurierbare, konservative Parallelität. Überbelegung führt zu einer sichtbaren Warteschlange oder Ablehnung, nicht zu unbegrenzt gestarteten Encodern. Ein Streamfehler darf andere Streams und Datenimporte nicht beenden.

## 7. Zustandsmaschine und zuverlässige Steuerung

Implementiere persistente Soll- und Istzustände für Profil, Sendesitzung, Runner und YouTube separat. Die Oberfläche zeigt beispielsweise konfiguriert, bereit, startet, lokaler Test, Vorschau, live, stoppt, beendet, gestört und Autorisierung erforderlich. Verwende YouTube-Zustände entsprechend ihrer tatsächlichen Semantik.

Start/Stop/Restart sind idempotente, asynchrone Operationen mit eigener ID, Ergebnis und Fehlerzustand. Zwei Klicks oder doppelte Jobs dürfen keine zwei Sendungen erzeugen. Verwende Datenbankconstraints und Transaktionen zusätzlich zu Anwendungsprüfungen. Nach unklarem Ausgang eines externen API-Aufrufs zuerst abgleichen, nicht blind erneut eine Ressource anlegen.

Ein manuelles Stop hat Vorrang vor früher geplanten Restarts und muss dauerhaft gespeichert werden. Verspätete Jobs dürfen es nicht rückgängig machen. Nach Runner-, Broker- oder Serverneustart dürfen nur ausdrücklich aktivierte Wiederanlaufregeln gelten. Standardmäßig startet keine neue YouTube-Sendung automatisch.

Ein Encoder-Neustart innerhalb einer laufenden Sendung ist etwas anderes als das Beenden und Neuerstellen eines Broadcasts. Beschreibe das im UI. Beendete YouTube-Broadcasts nicht wie pausierbare Sitzungen behandeln. Neue Sitzungen erhalten ihre tatsächlichen externen IDs.

Auch fehlgeschlagene Stop-Aufrufe, getrennte Netzwerkverbindungen und widersprüchliche Zustände müssen behandelt werden: lokales Encoding sicher beenden, externen Zustand als unbekannt bzw. noch offen anzeigen und begrenzt abgleichen. Behaupte keine vollständige externe Beendigung, solange sie nicht bestätigt ist.

Der Not-Aus betrifft nur vom System verwaltete Profile und Sitzungen. Fremde oder manuell im Kanal gestartete Sendungen nicht ungefragt verändern. Kontrolliere Zugehörigkeit von Konto, Kanal, Stream und Broadcast vor jeder schreibenden Aktion.

## 8. Vollständige YouTube-Anbindung

Implementiere einen echten Provider auf Grundlage der offiziellen YouTube Data API/Live Streaming API und einen getrennten Testprovider. Ein Testprovider allein ist keine fertige YouTube-Integration.

Implementiere serverseitigen OAuth-Login mit Offlinezugriff, minimal notwendigen Scopes, überprüftem State, sicherer Redirectbehandlung, Tokenrefresh, Widerruf und sauberer Reautorisierung. Verwende PKCE, soweit für den gewählten dokumentierten Flow unterstützt. Speichere Refresh-Tokens verschlüsselt; der Schlüssel liegt außerhalb von Repository und Datenbank, mit dokumentierter Rotation und Wiederherstellung. Ein API-Schlüssel allein ersetzt keine Autorisierung für Kanaländerungen.

Nach Freigabe durch den Betreiber muss die Oberfläche einen Kanal verbinden, passende Broadcasts/Streams anlegen oder explizit ausgewählte vorhandene zuordnen, Metadaten setzen, Ressourcen binden, Vorschau/Test steuern, live schalten, beenden und Status/Fehler anzeigen können. Eine dauerhaft stabile Live-URL oder unbegrenzte parallele Sendungen dürfen nicht versprochen werden, wenn die Plattformbedingungen das nicht garantieren.

Prüfe beim Start die gewünschte Sichtbarkeit, Kanalberechtigung, Quellenbereitschaft, verfügbare Runnerkapazität und Konfiguration. Gib ein Startsignal nicht als Erfolg aus: Ermittle Ingestzustand und bestätigte Broadcasttransition. Bei Monitorstream und Autostart/Autostop halte die dokumentierte Reihenfolge ein. Standardmäßig sind externe Schreib-/Sendeaktionen gesperrt, Autostart/Autostop aus und neue Testkonfigurationen privat. Ein Betreiber kann sie gezielt freischalten; geänderte Zugangsdaten oder ein Deployment heben die Sperre nicht automatisch auf.

Implementiere spätere Zeitplanung mit Speicherung in UTC, Anzeige in Europe/Berlin, DST-Tests, eindeutigen Terminen, begrenzten Wiederanläufen und deaktiviertem Standard. Ein genehmigter Zeitplan darf selbstständig laufen; beim Neustart dürfen keine alten Termine mehrfach nachgeholt werden.

Behandle API-Quoten, Rate-Limits, Backoff, verlorene Berechtigungen und fehlende Livestreamfreischaltung. Budgetiere Polling über alle Streams gemeinsam und nutze zulässige Sammelabfragen. Priorisiere Steueraktionen vor Komfortstatistiken. Zeige lokal geschätzte Quotanutzung als Schätzung, nicht als garantiertes Restkontingent.

Zeige tatsächlichen YouTube-Broadcastzustand, Ingestgesundheit und verfügbare Zuschauerzahlen mit Datenstand. Fehlende Statistiken bleiben unbekannt. Historische YouTube-Analytics benötigen passende Berechtigungen und haben gegebenenfalls Verzögerungen. Keine erfundenen Umsatz-/Zuschauerprognosen oder nicht zulässigen abgeleiteten Kennzahlen.

YouTube-API-Daten erhalten eigene Speicher-, Aktualisierungs-, Widerrufs- und Löschregeln nach den geltenden API-Bedingungen. Wende die untenstehende hydrologische Retention nicht pauschal auf Google-/YouTube-Daten an. Ergänze einen Trennen-/Datenlöschen-Ablauf mit klarer Trennung lokaler Daten und externer YouTube-Inhalte.

Dokumentiere die manuelle Google-Cloud-/OAuth-Einrichtung im Assistenten. Prüfe insbesondere Einschränkungen und mögliche Refresh-Token-Abläufe bei externen OAuth-Apps im Testing-Status. Fehlende Zugangsdaten verhindern echte Tests, aber nicht die Implementierung, Vertrags-/Fehlertests und lokale Videopipeline.

## 9. Verbindliche Standardentscheidung zur Datenaufbewahrung

Setze folgende konfigurierbare V1-Defaults für die eigenen hydrologischen Daten und Betriebsprotokolle um:

| Datenklasse | Standard |
| --- | --- |
| Messwerte in Originalauflösung | 90 Tage |
| Stundenaggregate | 730 Tage |
| Tagesaggregate | 3.650 Tage |
| Importprotokolle | 90 Tage |
| Bereinigte technische Logs | 14 Tage |
| Auditereignisse der Betreiberaktionen | 365 Tage |
| Temporäre Preview-/Testvideoartefakte | 7 Tage |

Stammdaten, aktive Profile, aktuell benötigte Zustände und gültige Referenzwerte nicht pauschal nach Zeit löschen. Für Korrekturrevisionen, Importverweise und benötigte historische Metadaten eine ausdrücklich dokumentierte, migrationssichere Regel definieren. Keine unerwarteten Kaskadenverluste durch vorhandene Fremdschlüssel.

Aggregate sind eigene abgeleitete Daten, keine Rohmessungen. Speichere mindestens Anzahl, Abdeckung, Minimum, Maximum, erste/letzte Beobachtung und die für korrektes Weiteraggregieren nötigen Summen/Gewichte. Fehlende Intervalle nicht auffüllen. Ungewichtete Mittelwerte von Stundenmitteln dürfen nicht als korrektes Tagesmittel erscheinen. Definiere Mittelwertsemantik, UTC-Zeitfenster und lokale Darstellung. Bewahre Extremwerte und korrigiere Aggregate bei nachträglichen Quelldatenänderungen, soweit Rohdaten noch verfügbar sind.

Vor Löschung: Aggregate erzeugen, prüfen und atomar als vollständig markieren. Löschungen erfolgen idempotent, gesperrt gegen konkurrierende Läufe und in begrenzten Batches. Unvollständige Aggregation blockiert die entsprechende Löschung. Beachte verspätete Daten, Abgleichcursor, notwendige Basiswerte für 24h-Kennzahlen und den Unterschied zwischen absichtlich verdichteter Historie und echten Quellenlücken. Importjobs dürfen gelöschte Zeiträume nicht endlos wieder nachladen.

Zunächst Dry-Run mit sichtbarem Löschumfang und dokumentiertem Backup-/Restore-Weg. Das erstmalige tatsächliche Löschen vorhandener Nutzdaten benötigt die ausdrückliche Aktivierung durch den Betreiber. Danach darf die konfigurierte Richtlinie automatisch laufen. Die Entwicklung wird nicht wegen dieser Aktivierung angehalten.

Zeige Richtlinie, nächsten Lauf, letzten Lauf, freigegebenen Zustand, Speicherumfang und geschätzte Einsparung im Control Center. Standardwerte dürfen ohne Codeänderung kontrolliert angepasst werden. Eine Verkürzung zeigt vorab den zusätzlichen Löschumfang.

Die genannten 25 GB/Jahr sind bisher eine Schätzung, kein nachgewiesener Verbrauch. Ermittle Tabellen- und Indexgrößen, tatsächliche Zuwachsraten und nachvollziehbare Prognosen mit Annahmen. Verwechsle logisch gelöschte Daten, wiederverwendbaren Datenbankplatz und unmittelbar freigegebenen Dateisystemplatz nicht. Kein automatisches blockierendes VACUUM FULL während laufender Streams.

## 10. Offene Updates selbstständig prüfen

Ja: Prüfe alle aktuellen Dependency-PRs ohne Rückfrage einzeln. Ermittle aktuelle Paketversionen, offiziellen Changelog, Breaking Changes, Sicherheitsrelevanz und Kompatibilität. Erfasse Entscheidung und Resultate in `docs/DEPENDENCY_REVIEW.md`.

Sinnvolle sichere Updates integrierst du auf dem Entwicklungsbranch mit echten Lockfileänderungen, gezielten Tests und anschließendem vollständigem Integrationslauf. Erhalte die Nachvollziehbarkeit zu den vorhandenen Dependabot-PRs. Ändere oder merge deren Branches nicht pauschal.

Ein Major-Update wird nicht allein wegen einer höheren Versionsnummer übernommen. Wenn es den vorgesehenen Stack verletzt, unverhältnismäßig migrieren müsste oder nachweislich fehlschlägt, bleibe auf einer unterstützten kompatiblen Version und dokumentiere die Zurückstellung. Patch/Minor ist ebenfalls kein Ersatz für Prüfung. Erfinde keine erfolgreiche Sicherheitsprüfung, wenn ein Scanner nicht ausgeführt werden konnte.

Halte Updatearbeiten überschaubar; die Betreiber- und Streamingfunktionen dürfen nicht durch einen unnötigen Frameworkwechsel verdrängt werden. Tests oder Sicherheitsprüfungen dürfen nicht abgeschwächt werden, um eine Aktualisierung grün zu bekommen.

## 11. Betrieb, Fehlerfälle und Ubuntu

Erweitere lokale und produktionsnahe Compose-Konfigurationen. Der vollständige lokale Testbetrieb einschließlich Control Center, echter Videoausgabe und Testziel muss ohne Google-Konto möglich sein. Die bestehende Demo bleibt getrennt vom Live-Datenbetrieb.

Vorhandene produktive Daten bleiben bei Updates erhalten. Dokumentiere Initialisierung, Migrationen, Backup, Restore, Rückkehr zur vorherigen Version und Grenzen rückwärts inkompatibler Migrationen. Datenbank, Redis, Runnersteuerung und lokale RTMP-Testziele dürfen in der Produktionsvariante nicht öffentlich freigegeben sein. Der produktive Browser-/Steuerzugang läuft über HTTPS und Authentifizierung.

Implementiere Healthchecks, Dienstneustarts, begrenzte Logs, Plattenplatzüberwachung und sichtbare Betriebswarnungen. Optional externe Benachrichtigungen nur über konfigurierbare, standardmäßig deaktivierte Ziele. Ein Datenquellenausfall zeigt Datenalter/Wartungszustand und erfindet keine Ersatzmessungen. Kein automatischer Wechsel auf Demodaten in einer echten Sendung.

Erhalte und teste Backups. Für zusätzliche Secrets, Konfiguration und Verschlüsselungsschlüssel braucht es eine dokumentierte, sichere Backupstrategie; ein reines Datenbankbackup ist nicht ausreichend. Stelle in eine separate Testdatenbank wieder her, niemals ungefragt über vorhandene Nutzdaten. Backuplöschung und Videoretention nicht verwechseln.

Bereite einen Ubuntu-Installations-/Updateweg ohne erforderliche manuelle Codeänderungen vor. Dokumentiere die tatsächlich geprüfte Architektur, CPU-/RAM- und Bandbreitenmessungen, Hardware-Encoding nur wenn getestet und verbleibende Plattformgrenzen. Kein Serverkauf, kein Cloud-Deployment und keine öffnungswirksamen Firewalländerungen ohne Auftrag.

## 12. Tests und überprüfbare Abnahme

Neue Funktionen brauchen passende Unit-, API-, Integrations- und Browsertests. Bestehende Tests und öffentlicher Pegelmonitor dürfen nicht regressieren. Prüfe Migrationen gegen vorhandene Datenstrukturen und nicht nur eine leere Datenbank.

Pflichtfälle:

1. Login, Rollen, CSRF, Objektzugehörigkeit, verbotene Aktionen, sichere Secret-Ausgaben und Auditierung.
2. Profil erstellen/duplizieren/konfigurieren, Vorschau, Persistenz und Wiederherstellung nach Neustart; mobile Bedienung ohne horizontale Überläufe.
3. Echter Browser rendert die Pegelkarte; Videoaufnahme mit FFmpeg; `ffprobe` bestätigt Codec, Bildrate, Auflösung und nutzbare Dauer. Sichtprüfung extrahierter Frames sowie Browserkonsole. Eine PNG-Datei allein beweist kein Videoencoding.
4. Echter lokaler Videoempfang über ein isoliertes Testziel, nicht nur ein gemockter erfolgreicher Start. Dashboardänderungen kommen im Video an. Veraltete Daten und Wartungszustände sind sichtbar.
5. Zwei parallele lokale Profile; Stop/Fehler eines Profils beeinträchtigt das andere und den Import nicht. CPU/RAM/FPS und Framesverluste messen.
6. Doppelklick, doppelte Jobs, paralleles Start/Stop, Lease-Verlust, verwaiste Prozesse, Brokerunterbrechung, Browser-/Encoderabsturz und Serverneustart. Manueller Stop bleibt wirksam.
7. YouTube-Adapter mit kontrollierten Antworten für OAuthrefresh, Tokenwiderruf, Quotenfehler, fehlende Rechte, verzögerte Transitions, bereits beendete Events und Timeout nach externem Erfolg. Keine externe Schreibaktion in normaler CI.
8. Retention-Dry-Run, Aggregationsfehler, Duplikate, Korrekturen, Messlücken, Sommerzeit, Grenzen, Abbruch/Wiederaufnahme, Fremdschlüssel und Schutz der aktuellen Dashboards.
9. API-Schema/Frontendtypen, Lint, Typecheck, Tests, Build, Sicherheitschecks und CI für den neuesten Commit. Kein alter grüner Lauf als Nachweis eines neueren Commits.
10. Frischer Checkout, vollständiger lokaler Start, Migrationslauf, Login, Profile, Video-Teststart/-stop, Backup/Restore und Upgrade vom aktuellen Ausgangsstand.

Nutze vorhandene Werkzeuge und implementiere geeignete wiederholbare Prüfskripte. Lokale Video-Smokes laufen mit begrenzter Dauer und Artefaktgröße. Ein längerer Stabilitätstest soll real ausgeführt werden, soweit die Umgebung ihn erlaubt. Ein beschleunigter Test ist kein Nachweis für 24 Stunden Betrieb. Nicht geprüfte echte YouTube-Sendung, Ubuntu-Host und 24h-Dauerlauf ausdrücklich offen halten.

## 13. Meilensteine und Endzustand

Erweitere die Roadmap ab M8, ohne M1–M7 neu zu erfinden:

- M8: Analyse, gezielte Dependency-Prüfung, Modelle, Berechtigungen und Control-Center-Grundlage.
- M9: Profile, Konfiguration, Quellen-/Systemübersicht, Telemetrie und Retention.
- M10: echter Browser-/Encoder-Runner, lokale Ausgabe, Parallelität und Zustandsmaschine.
- M11: echter YouTube-Provider, OAuth, vollständige Steuerung, Planer und Testprovider.
- M12: integrierter Betrieb, Fehlertests, Sicherheit, Ubuntu-Vorbereitung und Endabnahme.

Diese Reihenfolge ist anpassbar, aber alle Bereiche sind Teil des Auftrags. Erstelle eine prüfbare Abnahmematrix. Pro Meilenstein: umgesetzt, tatsächlich getestet, Ergebnis/Artefakt, Einschränkungen und nächster konkreter Schritt. Verwechsle implementiert, lokal geprüft, CI-geprüft und auf YouTube/Ubuntu produktiv geprüft nicht.

Der Auftrag ist nicht erfüllt durch ein neues Menü mit Platzhaltern, Buttons ohne Backend, einen ausschließlich gemockten Runner, eine OBS-Anleitung statt integrierter Steuerung oder ein fertiges Dashboard ohne verbundenen Datenfluss.

## 14. Abschluss und Weiterarbeit bei Sitzungsgrenzen

Liefere den vollständigen Quellcode, Migrationen, Lockfiles, Compose-Dienste, Konfiguration, API-Dokumentation und Tests auf dem erlaubten Branch. Stelle einen PR mit nachvollziehbarem Umfang und Nachweisen bereit. Erfinde keinen erfolgreichen Push oder Merge, wenn Werkzeuge fehlen.

Aktualisiere README, Architektur, Datenmodell, API, Streaming, Sicherheit, Aufbewahrung, Betriebs- und Ubuntu-Anleitung sowie `docs/PROGRESS.md`. Ergänze einen kurzen Start-Hier-Abschnitt für einen Betreiber am iPhone, der später eine bereits installierte Instanz verwalten will. Ein iPhone ist die Bedienoberfläche, nicht der Host der Container.

Der Abschlussbericht nennt: Version/Commit/Branch, implementierte Anforderungen, exakte ausgeführte Befehle und Ergebnisse, gesichtete Screenshots/Videonachweise, tatsächlich existierende Startbefehle, Datenmodus, Ressourcenmessungen, Sicherheitsgrenzen und offene externe Schritte. Gib an, welche Funktionen ohne Google-Konto funktionieren und wie nach sicherer Autorisierung der erste echte Sendetest durchgeführt wird.

Falls die Sitzung endet, committe einen konsistenten Zwischenstand, dokumentiere unerledigte Punkte und einen präzisen Fortsetzungsauftrag. Behaupte keine Hintergrundarbeit oder garantierte Fortsetzung außerhalb der tatsächlichen Laufzeit. Nimm bei Fortsetzung den aktuellen Repository-Stand wieder auf und überschreibe keine inzwischen hinzugekommenen Arbeiten.

Beginne jetzt mit der Repository-Analyse und anschließend direkt mit der Umsetzung. Keine erneute Grundsatzplanung und keine Rückfragen zu den oben festgelegten Standardentscheidungen.

---

## Dokumentationsgrundlage für die Umsetzung

Die folgenden offiziellen Einstiege wurden für diesen Folgeauftrag am 26. Dezember 2026 konsultiert. Prüfe sie bei der Implementierung erneut und verknüpfe zusätzlich die konkreten Dokumentationen der tatsächlich verwendeten Paketversionen. Die Links ersetzen keine Prüfung des Repository-Codes und der aktuellen API-Verträge.

- YouTube Live Streaming API Overview: `https://developers.google.com/youtube/data/live/getting-started`
- Life of a Broadcast: `https://developers.google.com/youtube/data/live/life-of-a-broadcast`
- Live broadcasts transition: `https://developers.google.com/youtube/data/reference/rest/v3/liveBroadcasts/transition`
- Live stream resource / RTMPS ingestion: `https://developers.google.com/youtube/data/reference/rest/v3/liveStreams`
- YouTube OAuth authorization: `https://developers.google.com/youtube/data/guides/authentication`
- OAuth for web server applications: `https://developers.google.com/identity/protocols/oauth2/web-server`
- OAuth token expiration: `https://developers.google.com/identity/protocols/oauth2`
- Encoder settings: `https://support.google.com/youtube/answer/2853702`
- YouTube API developer policies: `https://developers.google.com/youtube/terms/developer-policies/`
- YouTube Analytics data model: `https://developers.google.com/youtube/analytics/data_model`
- FFmpeg capture devices: `https://ffmpeg.org/ffmpeg-devices.html`

Dieser Folgeauftrag ist eine Implementierungsspezifikation. Er ist kein Nachweis, dass die neuen Funktionen bereits im Repository vorhanden oder getestet sind.
