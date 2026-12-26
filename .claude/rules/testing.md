---
paths:
  - "backend/**/tests/**"
  - "frontend/**/tests/**"
  - "frontend/**/*.test.*"
  - "tests/**"
  - ".github/workflows/**"
---
# Verifikation

Normale Tests ohne Live-Quellen; fixe Zeit und eindeutig gekennzeichnete Fixtures.
Backend gegen PostgreSQL/PostGIS, Frontend mit tatsächlichen Fehler-/Leerzuständen.
Jeder Bugfix erhält einen Regressionstest. Keine entfernten Assertions,
pauschalen Skips oder verschluckten Exceptions, um grüne Tests zu erreichen.
Exakte Befehle und Ergebnisse nennen. Kit-Prüfung, Unit-Tests, Containerintegration,
Browserprüfung und Serverdeployment sind unterschiedliche Nachweise.
[Teststrategie](../../docs/TESTING.md) und [Fortschritt](../../docs/PROGRESS.md) pflegen.
