# ADR 0004: Runner, eigenes Datenbankimage und Betrieb auf einem Server

Status: akzeptiert, 2026-12-26.

**Runner als eigener Container, der sich seine Aufträge holt.** Browser und Encoder laufen
dauerhaft und dürfen Importe nicht blockieren; deshalb kein Celery-Task. Der Runner fragt den
Sollzustand ab, statt gesteuert zu werden: Er braucht weder offene Ports noch den
Docker-Socket, und ein Neustart auf einer Seite führt von selbst wieder zusammen. PostgreSQL
hält Sollzustand und IDs, Leases verhindern doppelte Encoder.

**Bildschirmaufnahme mit Xvfb, Chromium und x264.** Die vorhandene React-Ansicht bleibt die
einzige Darstellung. Eine GPU wird nicht vorausgesetzt.

**Eigenes Datenbankimage** aus dem offiziellen PostgreSQL-Image und dem PostGIS-Paket des
PostgreSQL-Projekts mit fester Version. Damit laufen x86-64 und ARM64 nativ.

**Bauen auf dem Server statt eigener Registry.** Kein weiterer Dienst und keine Zugangsdaten
für Images. Nachteil: Ein Build kostet CPU; der Runner hat deshalb Vorrang.

**Deployment über einen eingeschränkten SSH-Schlüssel.** GitHub kann ausschließlich „rolle
Commit X von main aus“ auslösen, nach Freigabe durch den Inhaber. Alle Geheimnisse der
Anwendung bleiben auf dem Server.

**Sicherungen mit pg_dump und restic** in einem Container, der als einziger das externe Ziel
kennt. Verlustgrenze ein Tag. Für engere Grenzen wäre WAL-Archivierung nötig.
