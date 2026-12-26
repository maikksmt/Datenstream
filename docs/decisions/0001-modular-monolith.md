# ADR 0001: Modularer Django-Monolith

Status: akzeptiert für das MVP.

**Kontext:** Mehrere künftige Datenthemen teilen Verwaltung, Qualitätsregeln und
Visualisierung, sollen aber unabhängige Fachmodelle behalten.

**Entscheidung:** Django/DRF mit Fach-Apps, Services und HTTP-Adaptern. Celery-
Prozesse separat, aber gleicher Code/Release. PostgreSQL als dauerhafte Datenbasis.
React ist eine getrennte Build-Komponente, kein eigener fachlicher Microservice.

**Alternativen:** Microservices erhöhen Deployment-/Vertragskosten ohne belegten
Bedarf. Ein einziges generisches Messdaten-EAV-Modell verwischt Fachsemantik.
Nur Django-Templates wären möglich, MapLibre/ECharts und spätere interaktive
Dashboards rechtfertigen hier den festgelegten TypeScript-Frontend-Build.

**Folgen:** Einfache lokale Umgebung und konsistente Transaktionen. Modulgrenzen
müssen im Code respektiert werden. Änderungen am Stack nur mit begründetem ADR,
nicht bei jeder Agentensitzung neu diskutieren.
