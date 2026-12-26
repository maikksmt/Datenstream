---
paths:
  - "infrastructure/**"
  - "compose*.yaml"
  - "**/Dockerfile"
  - "scripts/**"
  - ".github/**"
---
# Infrastruktur

Konfiguration lokal/produktiv ausdrücklich trennen. Basis-Compose ohne öffentliche
Backendports; keine Development-Bindmounts und keine Entwicklungsserver in
Produktion. Reproduzierbare Versionen, persistente Volumes, Logs/Healthchecks.
Migrationen einmalig; nur ein Beat. Keine Datenlöschung im normalen Start/Stop.
CI mit minimalen Rechten und gepinnten Actions, keine Secrets in PR-Jobs.
Produktionsprüfungen nicht mit lokalen Settings durchführen. Echte Deployment-
Dateien erst als einsatzbereit bezeichnen, nachdem ihre konkrete Kombination
geprüft wurde. [Runbook](../../docs/DEPLOYMENT_UBUNTU.md).
