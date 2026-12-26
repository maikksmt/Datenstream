# Prüfung der Abhängigkeiten, 2026-12-26

Verbindlich sind die Lockfiles. Geprüft wurden die offenen Dependabot-Vorschläge und die
Basisimages gegen die Release Notes und die eigenen Tests.

## Übernommen

| Paket | Stand | Grund |
| --- | --- | --- |
| Node.js | 26.15.1 | aktuelle LTS-Reihe, gleiche Version in Image, CI und `.node-version` |
| @types/node | 26.6.12 | passend zu Node 26 |
| Playwright | 1.66.1 | gegen die Browsertests geprüft |
| cryptography | 51.0.1 (neu) | verschlüsselt gespeicherte OAuth-Token und Streamschlüssel |
| MediaMTX | 1.23.0 (neu, per Digest) | nur lokales Testziel, kein Dienst nach außen |
| Datenbankimage | PostgreSQL 17, PostGIS 3.7.0 (eigenes Image) | `postgis/postgis` gibt es nur für x86-64; gleiche Hauptversion, vorhandene Volumes bleiben nutzbar |

## Zurückgestellt

| Paket | Grund | Wieder prüfen |
| --- | --- | --- |
| Django 6.1 | keine LTS-Reihe: Sicherheitsupdates bis Dezember 2027, 5.2 LTS bis April 2028; drf-spectacular nennt 6.1 noch nicht | mit 6.2 LTS (geplant April 2027) |
| Python 3.15 | Celery 5.7, Kombu und Billiard nennen 3.14 als höchste unterstützte Version | wenn sie folgen; 3.14 wäre bis dahin der mögliche Zwischenschritt |
| TypeScript 7 | openapi-typescript verlangt `^5`, typescript-eslint `<6.1` | wenn beide folgen |

PostgreSQL-Hauptversionen nie nur über das Image wechseln; dafür ist ein eigener Umzug nötig.
