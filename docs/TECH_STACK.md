# Technologien und Versionsstrategie

Stand der Dokumentationsprüfung: 2026-12-26. Keine Pakete wurden für eine
Datenstream-Anwendung installiert; es gibt noch keine Anwendung-Lockfiles.

| Komponente | Festlegung | Umsetzungsprüfung |
| --- | --- | --- |
| Python | 3.13, aktueller unterstützter Patch dieser Reihe | Container und CI identisch |
| Django | 5.2 LTS, Bereich >=5.2,<5.3 | neuesten kompatiblen Sicherheitspatch auflösen |
| DRF | stabile Version mit Django-5.2-/Python-3.13-Unterstützung | offizielle Requirements und Installation testen |
| API-Schema | drf-spectacular | DRF-Kompatibilität plus Schemagenerierung |
| Datenbank | PostgreSQL 17 mit kompatiblem PostGIS | gewähltes Image, psycopg, GEOS/GDAL prüfen |
| Jobs | stabile kompatible Celery-Version, Beat separat | Redis-Transport und Integrationstest |
| Broker/Cache | unterstützte Redis-Version | gewählte Version und deren Lizenz dokumentieren |
| HTTP | HTTPX | Timeouts, Mock-Transport, Wiederverwendung des Clients |
| Frontend | React, TypeScript, Vite | gegenseitig kompatible stabile Versionen |
| JS-Laufzeit | unterstützte Node-LTS-Version | Vite-Anforderungen, keine ungebundene latest-Installation |
| Karte/Diagramm | MapLibre GL JS, Apache ECharts | WebGL, CSP, lokale Assets, Bundle-Test |
| Python-Tools | uv, Ruff, pytest, pytest-django | echte Lockauflösung und Testlauf |
| JS-Tools | npm, Vitest, Playwright | package-lock.json und npm ci |
| Produktion | Gunicorn und Caddy 2; Docker Compose | HTTPS-/Proxy-/Static-Integration prüfen |

Django 5.2 unterstützt Python 3.13. Die Wahl der LTS-Reihe ist bewusst; ein
neueres Django-Major ist nicht automatisch besser geeignet. Quellen:
[Django 5.2](https://docs.djangoproject.com/en/5.2/releases/5.2/),
[Support](https://www.djangoproject.com/download/),
[DRF](https://www.django-rest-framework.org/).

## Ablauf der Versionsauflösung (M1)

1. Vorhandene Manifeste/Lockfiles zuerst lesen. Offizielle versionsbezogene
   Dokumentation und Release Notes prüfen, keine alten Chat-Versionen übernehmen.
2. Gewählte stabile Versionen begründen; Sicherheitsstatus und Laufzeitkompatibilität
   prüfen. Auflösung in sauberer Umgebung ausführen.
3. `backend/uv.lock`, `frontend/package-lock.json`, Python-/Node-Version und
   Container-Imageversionen committen. Keine handgeschriebenen Lockfiles.
4. Tests, Frontend-Build und Migrationen ausführen. Ergebnis und Datum hier ergänzen.
5. Reproduzierbare Installation mit `uv sync --locked` und `npm ci`; Container nicht
   mit ungebundenem `latest`. Für Releases Image-Digests dokumentieren.

Quellen: [uv](https://docs.astral.sh/uv/concepts/projects/sync/),
[Node-Releases](https://nodejs.org/en/about/previous-releases),
[Vite](https://vite.dev/guide/),
[GeoDjango](https://docs.djangoproject.com/en/5.2/ref/contrib/gis/install/).

Ubuntu 24.04 LTS ist die primäre geplante Referenzplattform; Ubuntu 26.04 LTS kann
nach gesondertem Test ergänzt werden. Docker dokumentiert beide als unterstützte
Hosts. Die Python-Version kommt aus dem Container, nicht aus dem Host-Python.
Quelle: [Docker auf Ubuntu](https://docs.docker.com/engine/install/ubuntu/).

## Tatsächlich nachgewiesen

Nur die Standardbibliotheks-Tools dieses Kits werden bei Auslieferung getestet.
Versionsmatrix der Anwendung: **offen bis M1**. Claude-Code-Konfiguration ist
nach offiziellen Formaten vorbereitet, aber kein erfolgreicher Lauf in einer
konkreten Claude-Code-Installation wird vorweggenommen.
