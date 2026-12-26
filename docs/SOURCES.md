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

Der Anwendungscode steht unter Apache-2.0. Karte und Bearbeitung sind in
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) belegt.

## Bei der Umsetzung geprüft (2026-12-26)

| Thema | Quelle | Ergebnis |
| --- | --- | --- |
| Python-Versionen | https://docs.djangoproject.com/en/5.2/faq/install/ | Django 5.2 unterstützt 3.10 bis 3.14 |
| PostGIS/GEOS/GDAL | https://docs.djangoproject.com/en/5.2/ref/contrib/gis/install/geolibs/ | siehe TECH_STACK.md |
| Celery | https://docs.celeryq.dev/en/stable/ | Python 3.8 bis 3.13 |
| MapLibre 6 | https://maplibre.org/maplibre-gl-js/docs/ | nur ESM, WebGL 2, Worker als eigene Datei |
| YouTube Encoder | https://support.google.com/youtube/answer/2853702 | Bitraten, Keyframes, RTMPS |
| YouTube Freischaltung | https://support.google.com/youtube/answer/9228390 | bis zu 24 Stunden |
| YouTube Live API | https://developers.google.com/youtube/v3/live/docs | liveStream und liveBroadcast getrennt |
| OAuth-Veröffentlichung | https://support.google.com/cloud/answer/15549945 | „Testing“ läuft nach 7 Tagen ab; Personal und In production nicht |
| Oracle Always Free | https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm | 2 OCPU/12 GB ARM, 20 GB Object Storage, Rückforderung unbenutzter Instanzen |
| Oracle S3-Schnittstelle | https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/s3compatibleapi.htm | Endpunkt und Customer Secret Key |
| GitHub-Umgebungen | https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments | Freigabe vor Zugriff auf Secrets |
| Karte | https://gdz.bkg.bund.de/ | VG2500, Lizenz im Archiv als PDF: dl-de/by-2-0 |
| PEGELONLINE | https://pegelonline.wsv.de/webservice/dokuRestapi | 788 Stationen, davon 739 mit Wasserstand; Einheiten cm, m+NN und m+PNP; ETag wird unterstützt |
