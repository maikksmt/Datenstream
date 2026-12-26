---
paths:
  - "backend/**/*.py"
  - "backend/pyproject.toml"
  - "backend/uv.lock"
---
# Backend

Vor Änderung Modelle, Services, Tests, Migrationen und installierte Versionen lesen.
Offizielle versionsbezogene Dokumentation prüfen. Django/DRF-Konventionen nutzen;
kein eigener Ersatz für ORM, Auth oder Serializer ohne Begründung.
HTTP nur in Adaptern, Orchestrierung in Services, keine Netzwerkaufrufe in Views,
Modulimporten, Model-Save-Hooks oder Migrationen. Zeit UTC-aware, Werte Decimal,
Constraints in der DB. Transaktionen klein; Imports idempotent und revisionsfähig.
API anonym nur lesend; Limits, Permissions, Queryzahl und Schema testen.
Migrationsänderungen selbst kontrollieren. Kein SQLite-Ersatz für PostGIS-Abnahme.
[Architektur](../../docs/ARCHITECTURE.md) und [Datenmodell](../../docs/DATA_MODEL.md).
