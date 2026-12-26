# Mitwirken

Zuerst [AGENTS.md](AGENTS.md), [Architektur](docs/ARCHITECTURE.md) und den
[Fortschritt](docs/PROGRESS.md) lesen. Für die spätere Anwendung Feature-Branches
wie `feat/m1-runtime-foundation` verwenden. Keine direkten umfangreichen Änderungen
an `main`, sobald dort Anwendungscode besteht.

Ein Pull Request enthält Anlass, Anforderungs-IDs, betroffene Komponenten,
ausgeführte Prüfungen, Datenbank-/API-Änderungen und betriebliche Auswirkungen.
Ungeprüfte Annahmen sichtbar lassen. Ein Screenshot ersetzt keinen Funktionstest.

Vor dem Commit Kit-Checks und relevante Anwendungstests ausführen. Neue
Abhängigkeiten begründen, offizielle Kompatibilität prüfen und Lockfiles erzeugen.
ADRs sind kurze begründete Entscheidungen, keine Ersatzimplementierung.

Kleine, verständliche Commits bevorzugen: `docs:`, `feat:`, `fix:`, `test:`, `chore:`.
Kein Commit von Laufzeitdaten, Bildschirmmitschnitten mit Zugangsdaten oder
persönlichen Claude-Einstellungen. Sicherheitsprobleme nach [SECURITY.md](SECURITY.md)
behandeln. Vor Beiträgen den [Lizenzstatus](docs/LICENSING.md) beachten.
