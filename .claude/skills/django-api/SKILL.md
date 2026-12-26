---
name: django-api
description: Django- und DRF-Funktionalität in Datenstream implementieren; für Modelle, Services, Admin, Migrationen, API-Endpunkte und Backendtests.
---
# Django-/DRF-Workflow

Lies AGENTS.md, bestehende Settings/Modelle/Tests, echte Paketversionen,
[Datenmodell](../../../docs/DATA_MODEL.md) und [API-Vertrag](../../../docs/API_SPECIFICATION.md).
Nutze offizielle Dokumentation der tatsächlich verwendeten Version.

1. Erwartetes Verhalten und Fehlerfälle mit Tests festhalten.
2. Modelle mit Unique Constraints, Indizes und expliziter Fachsemantik implementieren.
3. HTTP-Adapter von transaktionalen Services und API-Queries trennen.
4. Views/Serializer klein, Permissions explizit, Abfragelimits verpflichtend.
5. Admin nutzbar machen, aber kein anonymes Schreib-/Import-API erzeugen.
6. Migrationen erzeugen, prüfen und auf leerer PostgreSQL/PostGIS-DB testen.
7. API-Schema erzeugen und mit TypeScript-Vertrag konsistent halten.
8. Tests, Lint, Django-Checks und Queryzahlprüfungen ausführen.

UTC-aware-Zeit, Decimalwerte, quellenbezogene IDs und Originaleinheiten erhalten.
Kein `requests.get` in Views/Save-Signals und keine Netzwerkmigrationen. Fehlende
Messwerte nicht in 0 umwandeln. Korrekturen auditieren; ältere Daten nicht als
neuesten Wert setzen. Bulk-Operationen mit realen Datenbankconstraints absichern.

Ergebnis: Code, Migrationen, Tests und tatsächlich ausgeführte Nachweise.
Ausgelassene Prüfungen konkret benennen; keine bloßen „sollte funktionieren“-Zusagen.
