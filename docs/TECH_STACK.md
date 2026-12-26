# Technologien und Versionsstrategie

Stand der Dokumentationsprüfung und Auflösung: 2026-12-26. Verbindlich sind die
Lockfiles `backend/uv.lock` und `frontend/package-lock.json`.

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

## Aufgelöste Versionen

| Bereich | Versionen |
| --- | --- |
| Backend | Python 3.13.18, Django 5.2.20, DRF 3.18.3, drf-spectacular 0.30.0, Celery 5.7.0, redis-py 8.2.1, HTTPX 0.29.0, psycopg 3.3.11, Gunicorn 27.0.1 |
| Backend-Werkzeuge | uv 0.14.0, pytest 9.2.0, pytest-django 4.14.0, Ruff 0.17.8 |
| Datenbank | PostgreSQL 17, PostGIS 3.7.0: eigenes Image aus `postgres:17-trixie` (per Digest) und dem Paket des PostgreSQL-Projekts |
| Broker/Cache | Redis 8.12.2 (per Digest fixiert) |
| Verschlüsselung | cryptography 51.0.1 |
| Runner | Python 3.13.18, Chromium, FFmpeg und Xvfb aus Debian 13 |
| Sicherung | pg_dump 17 und restic aus Debian 13 |
| Lokales Testziel | MediaMTX 1.23.0 (per Digest fixiert) |
| Frontend | Node 26.15.1, React 19.3.1, TypeScript 5.9.3, Vite 8.4.6, MapLibre GL JS 6.23.1, ECharts 6.1.0 |
| Frontend-Werkzeuge | Vitest 5.1.2, Playwright 1.66.1, ESLint 10.17.0, Prettier 3.10.3, openapi-typescript 7.13.0 |
| Proxy | Caddy 2.11.9 |

## Bewusste Abweichungen vom neuesten Stand

- **PostGIS 3.7:** Die Django-5.2-Dokumentation nennt PostGIS 3.1 bis 3.4 als getestet und
  neuere Versionen als „möglicherweise“ lauffähig. Images mit älterem PostGIS enthalten
  aber veraltete PostgreSQL-17-Patches. Deshalb 3.7, abgesichert durch die eigenen Tests.
- **TypeScript 5.9** statt 7: openapi-typescript verlangt `^5`, typescript-eslint `<6.1`.
- Weitere Entscheidungen: [DEPENDENCY_REVIEW.md](DEPENDENCY_REVIEW.md).
- **packaging** ist direkte Abhängigkeit: kombu importiert es für Redis, deklariert es aber
  nicht. Ohne diese Zeile starten Worker und Beat im Produktionsimage nicht.
- **Python 3.13:** von Django 5.2 (3.10 bis 3.14) und Celery (3.8 bis 3.13) unterstützt.

MapLibre 6 benötigt WebGL 2. Fehlt es, zeigt das Dashboard einen Hinweis statt der Karte;
alle übrigen Bereiche funktionieren weiter.
