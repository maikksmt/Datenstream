# Anforderungen und Abnahme

Status: verbindlicher MVP-Zielvertrag. Nachweise je Anforderung: [PROGRESS.md](PROGRESS.md).

## Produktziel

Eine eigene Datenplattform zeigt regelmäßig aktualisierte, geografisch verortete
Informationen zu Deutschland. Pro Thema ein Dashboard; zunächst ausschließlich
PEGELONLINE-Wasserstände. Der Pegelmonitor ist informationsorientiert, kein
Warnsystem und kein Instrument für sicherheitskritische Entscheidungen.

## Muss-Anforderungen

| ID | Anforderung | Nachweis |
| --- | --- | --- |
| R01 | Bestehendes Repository analysieren, Django/DRF modular aufbauen | Architekturprüfung und dokumentierte Versionsauflösung |
| R02 | Stationskatalog, Wasserstandsreihen und Quellenmetadaten importieren | Fixture- und PostgreSQL-Integrationstests |
| R03 | Aktuelle Werte plus historische Zwischenwerte speichern | Backfill-/Reconciliation-Test mit ausgefallenen Abrufen |
| R04 | Deutschlandkarte mit echten Stationskoordinaten und eigener Basiskarte | Browserprüfung ohne fremde Tile-Server |
| R05 | 24h-Verläufe und Änderungen mit klaren Zeitbezügen anzeigen | definierte Kennzahlentests und Browserprüfung |
| R06 | Fehlende, alte, gestörte und unbekannte Daten unterscheiden | Zustandsmatrix in API- und UI-Tests |
| R07 | Lesende, versionierte API mit Limits und OpenAPI liefern | Schema- und Berechtigungstests |
| R08 | Wiederholte/parallele Importe ohne Dubletten und Zeitrücksprung | Unique Constraints, Lock- und Korrekturtests |
| R09 | Django-Admin für Stammdaten, Importstatus und Konfiguration | Admin-Smoke-Test ohne öffentliches Schreib-API |
| R10 | Feste Streamansicht 1920x1080 ohne Interaktion | Playwright-Screenshot und Layouttests |
| R11 | Lokaler Start mit dokumentiertem Docker-Compose-Ablauf | frischer Checkout, Build, Migration, Bootstrap, Browser |
| R12 | Getrennte Ubuntu-Produktionskonfiguration vorbereiten | Compose-Konfiguration, Deploy-Checks, Runbook |
| R13 | Quellen, Messzeit, Aktualität und Disclaimer anzeigen | UI-Assertions |
| R14 | Weitere Datenquellen ohne Umbau der Pegelfachlogik zulassen | dokumentiertes Adapter-/Modulbeispiel, keine zweite echte Integration |
| R15 | CI, reproduzierbare Builds, Tests und Wiederanlauf | Lockfiles, CI-Läufe, Wiederanlauftest |
| R16 | Demo-Modus ausschließlich explizit und sichtbar | Live-Modus fällt niemals still auf Demo zurück |

## Nichtfunktionale Kriterien

Keine geheimen oder kostenpflichtigen Dienste für den lokalen Grundbetrieb.
Backend ist unabhängig vom Videoencoder. Browser fragt nur die eigene API ab.
Zeitreihenabfragen sind begrenzt; Karte liefert keine ganze Historie.
Ein warmes Dashboard-Snapshot soll bei 1.000 Teststationen und einem lokalen
Client auf dokumentierter Referenzhardware p95 unter 500 ms bleiben. Dies ist ein
**Messziel**, keine vorab garantierte Leistung. Lastszenario, Dauer und Ergebnis
aufzeichnen; Querypläne optimieren, bevor weitere Infrastruktur eingeführt wird.

Kein horizontaler Scrollbalken bei 1920x1080; Zahlen und Legenden aus einer
Videoperspektive lesbar. Oberflächensprache Deutsch. Bedienansicht zusätzlich
für typische Desktop- und Tabletbreiten; kein Anspruch auf eine identische
TV-Komposition auf kleinen Telefonbildschirmen.

## Ausbau zur Betriebsplattform

Die Aufträge [04](../prompts/04-control-center.md) und [05](../prompts/05-oracle-betrieb.md)
erweitern diesen Vertrag um Control Center, Streaming, YouTube, Aufbewahrung und Serverbetrieb.
Nachweise: [ACCEPTANCE.md](ACCEPTANCE.md).

## Bewusst außerhalb des ursprünglichen MVP

DWD/SMARD/UBA, Prognosen, amtliche Warnaggregation, Nutzerabonnements, automatische
YouTube-Übertragung, KI-Kommentierung, Kubernetes und öffentliche Schreib-APIs.
Kein vollständiges Flussnetz aller Bundesländer: Gewässerlinien dürfen später
als lizenzierte zusätzliche Kartenebene folgen. Q und Temperatur werden als
mögliche spätere Parameter berücksichtigt, aber im MVP nicht flächendeckend importiert.

## Definition of done

R01–R16 mit ausgeführten Nachweisen bewerten. Offene Sicherheits-/Datenintegritätsfehler
blockieren die Freigabe. Erst nach einem echten 24h-Probelauf einen Dauerbetrieb
behaupten; die Durchführung darf außerhalb einer begrenzten Agentensitzung liegen.
Nicht durchführbare Prüfungen gelten als **nicht geprüft**, nicht als bestanden.
