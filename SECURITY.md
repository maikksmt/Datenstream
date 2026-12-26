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

### Control Center und Streaming

- Anmeldung mit Sitzung, CSRF-Schutz und Sperre nach Fehlversuchen je Adresse und Konto;
  Rechte werden serverseitig geprüft, jede Änderung protokolliert.
- OAuth-Token und Streamschlüssel liegen verschlüsselt in der Datenbank, der Schlüssel nur in
  `.env`. Sie erscheinen weder in der API noch in Protokollen.
- Zugangsdaten erhalten nur die Dienste, die sie brauchen: YouTube nur Webdienst und
  Steuerungs-Worker, das Sicherungsziel nur der Dienst `backup`.
- Der Runner startet Chromium mit `--no-sandbox`, weil der Container keine Rechte für dessen
  Namespaces hat. Ausgleich: nur eigene interne Seiten, gesperrte fremde Adressen, kein Root,
  keine Capabilities, schreibgeschütztes Dateisystem, eigenes Netz ohne Datenbank.
- Kein Docker-Socket in irgendeinem Dienst, keine Shellbefehle aus der Oberfläche.
- Konten verwaltet nur ein Superuser: Wer Konten ändern darf, könnte sich selbst alle Rechte geben.
- Automatisches Deployment aus dem öffentlichen Repository: siehe
  [DEPLOYMENT_UBUNTU.md](docs/DEPLOYMENT_UBUNTU.md).

Deployment-Checks gegen Produktionssettings ausführen. Backups verschlüsselt,
außerhalb des Servers und mit geprüftem Restore vorhalten. Keine Migrationen
parallel in jedem Workerstart. Kein automatischer Datenbank-Downgrade beim Rollback.

Quellen: [Django-Checkliste](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
und [GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use).
