---
name: testing-quality
description: Änderungen an Datenstream verifizieren; für Regressionstests, CI, Integrations- und Browserprüfungen sowie ehrliche Abnahmeberichte.
---
# Qualitätsworkflow

Lies AGENTS.md, [Teststrategie](../../../docs/TESTING.md), Anforderungen und den
konkreten Diff. Vorhandene Tests ausführen, bevor neue Fehler der Änderung
zugerechnet werden. Befehl, Umgebung und Ausgangszustand dokumentieren.

## Schritte

1. Verhalten, Invarianten und gefährliche Randfälle identifizieren.
2. Reproduzierbaren Test mit fixen Daten/Zeiten erstellen; externe HTTP-Aufrufe mocken.
3. Datenbankfälle tatsächlich auf PostgreSQL/PostGIS prüfen.
4. Änderung klein implementieren; positive und negative Fälle erneut prüfen.
5. Lint/Typecheck/Migrations-/Schema-/Build-/Browsergates passend zum Diff ausführen.
6. Im Review Befund mit Pfad, Schweregrad, Folge und Reproduktionsweg liefern.

Keine pauschalen Skips, keine Fake-Testsuiten und kein automatisches Akzeptieren
neuer Screenshots ohne Sichtprüfung. Mock-Tests ersetzen weder echte DB-Integration
noch einen manuellen Stream-/Servernachweis. Überprüfe, dass Netzwerk-Mocks nicht
versehentlich echten Traffic zulassen.

## Abschluss

Trenne bestanden, fehlgeschlagen und nicht ausgeführt. Nenne tatsächliche
Testzahlen nur aus Laufprotokollen. Belege die relevanten Anforderungen, nicht
nur eine Coveragequote. PROGRESS.md aktualisieren; offene Blocker nicht verdecken.
