# Sicherheit

## Meldungen

Keine Zugangsdaten oder ausnutzbaren Details in öffentliche Issues schreiben.
GitHubs private Vulnerability Reporting nutzen, **sofern vom Inhaber aktiviert**;
andernfalls zunächst einen privaten Kontaktweg mit dem Inhaber vereinbaren.
Dieses Kit behauptet nicht, dass Reporting oder Branch Protection bereits aktiviert sind.

## Entwicklungsgrenzen

Keine echten Secrets in Git, Prompts, Logs oder Testartefakten. `.env.example`
enthält nur ungefährliche Vorgaben und leere Secret-Felder. Konfiguration beim
Produktionsstart validieren und bei fehlenden Geheimnissen abbrechen.
Externe URLs nur aus vertrauenswürdiger Konfiguration beziehen: keine offenen
Proxy-, URL-Import- oder SSRF-Endpunkte. API-Kommentare und Namen als Text rendern,
nie als ungefiltertes HTML. Abhängigkeiten, Kartendaten und Plugins prüfen.

Claude-Berechtigungsmuster sind zusätzliche Leitplanken, keine vollständige
Sandbox: Shell-Skripte können auf Dateien zugreifen. Betriebssystemrechte,
Secret-Isolation und Freigaben bleiben erforderlich. Kein `bypassPermissions`.

## Zielbetrieb

Django `DEBUG=False`, geeignete Hosts/Origins, CSRF-Schutz, sichere Cookies und
TLS an einem korrekt konfigurierten Reverse Proxy. Proxy-Header nur diesem Proxy
vertrauen. Datenbank, Redis und Gunicorn nicht öffentlich publishen. Keine
vorgegebenen Admin-Passwörter. Öffentliche API nur lesend; Verwaltungszugriffe
über authentifiziertes Admin und gegebenenfalls VPN/IP-Einschränkung.

Deployment-Checks gegen Produktionssettings ausführen. Backups verschlüsselt,
außerhalb des Servers und mit geprüftem Restore vorhalten. Keine Migrationen
parallel in jedem Workerstart. Kein automatischer Datenbank-Downgrade beim Rollback.

Quellen: [Django-Checkliste](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
und [GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use).
