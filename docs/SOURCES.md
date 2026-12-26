# Offizielle Quellen und Prüfstand

Dokumentationen am **2026-12-26** konsultiert. Dies ist eine Dokumentationsprüfung,
kein Dauerlasttest, keine juristische Freigabe und kein ausgeführtes Deployment.
Bei Umsetzung die Dokumentation der tatsächlich aufgelösten Versionen erneut lesen.

| Thema | Offizielle Quelle | Im Kit verwendet für |
| --- | --- | --- |
| Django 5.2 | https://docs.djangoproject.com/en/5.2/releases/5.2/ | LTS-/Python-Kompatibilitätsgrundlage |
| Django-Support | https://www.djangoproject.com/download/ | Versionsstrategie |
| Django-Deployment | https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/ | Produktionscheckliste |
| DRF | https://www.django-rest-framework.org/ | Requirements und API-Basis |
| DRF Release Notes | https://www.django-rest-framework.org/community/release-notes/ | Versionsprüfung, keine erfundene Patchfixierung |
| PEGELONLINE API | https://pegelonline.wsv.de/webservice/dokuRestapi | Endpunkte und Messsemantik |
| PEGELONLINE Leitfaden | https://pegelonline.wsv.de/webservice/guideRestapi | Historienfenster, Konservativentscheidung |
| PEGELONLINE Lizenz | https://pegelonline.wsv.de/gast/nutzungsbedingungen | Datenlizenz/Haftungsgrenzen |
| PEGELONLINE Überblick | https://pegelonline.wsv.de/webservice/ueberblick | fachliche Abdeckung |
| Claude Skills | https://code.claude.com/docs/en/skills | SKILL.md, lokale Skills |
| Claude Subagents | https://code.claude.com/docs/en/sub-agents | Agenten-Frontmatter und Tools |
| Claude Memory | https://code.claude.com/docs/en/memory | AGENTS-Import und Pfadregeln |
| Claude Settings | https://code.claude.com/docs/en/settings | Projekt-/lokale Settings |
| Claude Permissions | https://code.claude.com/docs/en/permissions | eingeschränkte Berechtigungen |
| Docker Produktion | https://docs.docker.com/compose/how-tos/production/ | lokaler/produktiver Betrieb |
| Docker Ubuntu | https://docs.docker.com/engine/install/ubuntu/ | Ubuntu-Basis und Ports |
| Celery | https://docs.celeryq.dev/en/stable/userguide/periodic-tasks.html | genau ein Scheduler |
| uv | https://docs.astral.sh/uv/concepts/projects/sync/ | Locking und reproduzierbare Syncs |
| MapLibre | https://maplibre.org/maplibre-gl-js/docs/ | Renderer-Grundlage |
| GitHub Pages | https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages | kein Python-Backendhosting |
| GitHub Actions | https://docs.github.com/en/actions/reference/security/secure-use | minimale Rechte, gepinnte Actions |

Weitere Implementierungsreferenzen (beim Einsatz versionsbezogen prüfen):
[GeoDjango](https://docs.djangoproject.com/en/5.2/ref/contrib/gis/),
[PostgreSQL 17](https://www.postgresql.org/docs/17/),
[PostGIS](https://postgis.net/documentation/),
[HTTPX](https://www.python-httpx.org/),
[drf-spectacular](https://drf-spectacular.readthedocs.io/en/latest/),
[React](https://react.dev/), [TypeScript](https://www.typescriptlang.org/docs/),
[Vite](https://vite.dev/guide/), [ECharts](https://echarts.apache.org/handbook/en/),
[Playwright](https://playwright.dev/docs/intro), [Caddy](https://caddyserver.com/docs/).

## Nicht mit Anbieterangaben verwechseln

Importbudget, Freshness-Schwellen, UI-Rotation, HTTP-Timeouts, Testziele und
Komponentenauswahl sind **eigene Projektentscheidungen**. Es wurden keine
verbindlichen PEGELONLINE-Abrufquoten behauptet. Detaildokumentation/Leitfaden
nennen unterschiedliche Historiengrenzen (31/30 Tage); das Kit wählt konservativ 30.

## Offene Quellenprüfung

Konkrete Karten-/Schrift-/Icon-Dateien sind noch nicht ausgewählt. Keine fremden
Skills oder Geometrien wurden ungeprüft mitgeliefert. Software-Lizenz bleibt offen.
