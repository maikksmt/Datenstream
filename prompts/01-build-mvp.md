# Auftrag: Datenstream-MVP vollständig implementieren

Du arbeitest als verantwortlicher Entwicklungsagent im vorhandenen Repository
`maikksmt/Datenstream`. **Implementiere die Anwendung, nicht nur ein weiteres
Konzept oder Gerüst.** Das Development Starter Kit ist die verbindliche Grundlage.
Lies CLAUDE.md einschließlich AGENTS.md, README.md, docs/PROGRESS.md und die für
jede Aufgabe einschlägigen Spezifikationen. Analysiere vor Änderungen den
aktuellen Code und respektiere bereits implementierte Teile.

## Ziel

Eine lokal startbare, später auf einem Ubuntu-Server betreibbare Django-/DRF-
Plattform mit einem vollständigen PEGELONLINE-Pegelmonitor. Modular für spätere
Datenquellen, aber jetzt keine weiteren echten Themen implementieren. GitHub ist
Repository/CI, nicht Backendhosting. Streamtaugliche Browseransicht vorbereiten;
kein echter YouTube-Stream und kein produktives Serverdeployment.

## Arbeitsweise

1. Prüfe Gitstatus, Branch, Remote, vorhandene Dateien und Umgebungswerkzeuge.
   Fremde Änderungen nicht überschreiben. Arbeite auf einem Feature-Branch.
2. Prüfe tatsächliche installierte Versionen, vorhandene Lockfiles und offizielle
   versionsbezogene Dokumentation. Löse kompatible stabile Abhängigkeiten auf.
3. Schreibe einen kurzen Arbeitsplan entlang M1–M7 und beginne unmittelbar danach
   mit Code und Tests. Erneute Architekturgrundsatzdiskussion ist nicht das Ziel.
4. Nutze passende lokale Skills und klar abgegrenzte Subagents. Reviewer unabhängig.
   Keine Agenten gleichzeitig an denselben Dateien/Migrationen/Lockfiles arbeiten lassen.
5. Triff gewöhnliche Detailentscheidungen selbst mit kleinstem tragfähigem Ansatz.
   Nur bei Secrets, irreversiblem Eingriff, Lizenzblockern oder fehlender Autorisierung
   stoppen. Keine Sicherheitskontrollen umgehen.
6. Nach jedem Meilenstein Tests ausführen, Ergebnisse und nächsten Schritt in
   docs/PROGRESS.md festhalten. Kleine nachvollziehbare Commits erstellen.

Dieser Auftrag erlaubt lokale Implementierung und lokale Tests. Commits und
Pushes auf den eigenen Feature-Branch im eindeutig passenden Repository sind
zulässig, soweit bestehende Werkzeugfreigaben es erlauben. Keine Änderungen an
fremden Repositories, keine Force-Pushes, kein automatisches Merge in main.
Ein Pull Request mit tatsächlichen Nachweisen kann vorbereitet werden; öffentliche
Produktionsfreigabe bleibt beim Inhaber. Fehlt GitHub-Schreibzugriff, lokal weiterarbeiten
und exakten Übernahmestand berichten, keine Veröffentlichung vortäuschen.

## Verbindlicher Stack

Django 5.2 LTS, DRF, drf-spectacular, PostgreSQL 17/PostGIS, Celery und Redis,
HTTPX, React/TypeScript/Vite, MapLibre GL JS, ECharts, uv, Ruff, pytest,
Vitest/Playwright, Docker Compose. Konkrete Paket-/Imageversionen nach offizieller
Kompatibilitätsprüfung auswählen, echt installieren und locken. Keine erfundenen
Lockfiles oder ungebundenen latest-Tags. Stackabweichungen nur begründet als ADR.

## M1 — Lauffähige Grundlage

Backend-/Frontend-Projekte, Settings für local/test/production, echte Lockfiles,
Basis- und lokale Compose-Konfiguration, Datenbank/Broker, Health-Endpunkte und
leere UI mit korrektem Zustand erstellen. Sichere lokale Secret-Initialisierung,
Migration genau einmal und interaktive Adminerstellung vorsehen. Quickstart aus
frischem Checkout prüfen; keine Standardpasswörter oder manuelle Codeänderungen
als Startvoraussetzung. Kit-CI erhalten, Anwendungs-CI ergänzen.

## M2/M3 — Datenkern und PEGELONLINE

Modelle/Constraints/Admin nach docs/DATA_MODEL.md. Services und HTTP-Adapter
sauber trennen. Stationsmetadaten, aktuelle W-Werte, initiale 48h-Historie und
laufenden Historienabgleich implementieren. Aktuelle Sammelwerte reichen nicht.
Abgleichcursor separat vom neuesten Wert, überlappende Fenster, Korrekturrevisionen,
begrenzte Retry-/Rate-/Concurrency-Strategie, Locking und Importprotokolle.
Management-Commands und Celery verwenden dieselben Services.

Offizielle Quellsemantik prüfen. UTC-aware speichern, Originaleinheiten und
Referenzgültigkeit bewahren. Source-Status, eigene Frische und Gefahreneinschätzung
nicht vermischen. Kein MHW als amtliche Hochwasserwarnung. Fehlende Historie
explizit sichtbar; keine erfundenen Werte. Normale Tests ohne Live-Netzwerk,
kleine echte Probe nur separat und nach dokumentiertem Budget.

## M4 — API

Lesende versionierte DRF-Endpunkte, Stationsliste/GeoJSON, Detailreihen,
Zeitfenster, Dashboard-Snapshot, reduzierte Statusinformationen und OpenAPI
implementieren. Permissions, Limitierung, Pagination, Fehlerformen und
Zeit-/Decimalformate testen. 24h-Kennzahlen mit dokumentierter Toleranz und
fehlender Basis als null. Keine öffentliche Importauslösung. API-Typen für
Frontend generieren; keine ad-hoc doppelt gepflegten Verträge.

## M5 — Vollständiger Pegelmonitor

Genaues Dashboard nach Spezifikation: Deutschlandkarte, reale Stationspunkte,
Kennzahlen, Änderungsrankings, Fokusstation, 24h-Diagramm, Datenalter, Quelle,
Legende und Disclaimer. Lokal ausgelieferte tatsächlich lizenzierte Geometrie
beschaffen und dokumentieren; keine erfundene Deutschlandform oder ungeprüfte
öffentliche Tile-Abhängigkeit. Dynamische Zustände für Initialimport, leer,
frisch, alt, unbekannt, gestört und offline. Expliziter Demo-Modus separat.

Streamroute 1920x1080 ohne Interaktion, Fokusrotation, Polling mit Backoff und
Cleanup. Karte/Chart nicht bei jedem Tick neu initialisieren. Browsertests,
Console-Prüfung, echte gesichtete Screenshots und zusätzliche Desktopgrößen.
Keine Platzhaltergrafiken als fertiges Dashboard ausgeben.

## M6 — Betrieb vorbereiten

Produktions-Compose ohne Dev-Bindmounts/öffentliche DB-Ports, Gunicorn, Caddy,
gebautes Frontend und Django-Static, sichere Settings, Healthchecks, persistente
Volumes, Logrotation und Wiederanlauf konfigurieren. Nur ein Beat. Deep-Link-
Routing/Admin/API-Prefixe prüfen. Backup/Restore-/Update-/Rollbackabläufe
implementieren und dokumentieren. Keinen echten Ubuntu-Host verändern.

## M7 — Nachweis und Übergabe

Relevante Prüfungen wirklich ausführen: Kit-Checks, Ruff, pytest mit PostgreSQL/
PostGIS, Migrationen/Checks, OpenAPI, TS-Check, Vitest, Build, Playwright,
Compose-Konfiguration und lokaler integrierter Start. Keine falschen Erfolgsmeldungen.
Sind Docker, Netzwerk oder Browser nicht verfügbar, alle übrigen Arbeiten
abschließen und die fehlenden Nachweise samt exakt ausführbaren Befehlen nennen.

README enthält zuletzt die **tatsächlich existierenden** Schritte für Clone,
Konfiguration, Start, Migration, Bootstrapimport, Admin, Dashboard, Tests und Stop
sowie den getrennten späteren Ubuntu-Weg. docs/PROGRESS.md auf realen Stand bringen.
Unabhängigen Review durchführen und wichtige Befunde beheben. Ein 24h-Dauerlauf
wird nur als bestanden gemeldet, wenn er tatsächlich durchgeführt wurde.

## Abschlussbericht

Nenne implementierte Anforderungen, Dateibereiche, aufgelöste Versionen,
ausgeführte Tests und Resultate, lokale Startbefehle, Branch/Commits/Pushstatus,
known limitations und nicht ausgeführte Prüfungen. Keine bloßen Zukunftsversprechen.
Das MVP ist nicht fertig, wenn es nur Platzhalter, Specs oder unverbundene
Komponenten enthält. Arbeite bis zum funktionalen Ergebnis oder einem präzise
belegten externen Blocker.
