---
name: deployment-readiness
description: Lokalen Start und Ubuntu-Deployment von Datenstream vorbereiten und prüfen; erstellt Konfigurationen und Runbooks, führt ohne ausdrücklichen Auftrag keinen produktiven Deploy aus.
---
# Betriebsbereitschaft vorbereiten

Lies AGENTS.md, bestehende Containerdateien und
[Ubuntu-Vertrag](../../../docs/DEPLOYMENT_UBUNTU.md).
Prüfe offizielle Docker-, Django-, Caddy- und Celery-Dokumentation der eingesetzten Versionen.

1. Lokale und produktive Konfiguration sauber trennen; Basis ohne öffentliche Backendports.
2. Reproduzierbare Images, Healthchecks, Volumes und begrenzte Logs konfigurieren.
3. Migrationen einmalig, genau ein Beat, keine impliziten DB-Resets.
4. Frontend-Deep-Links, Django-Static/Admin und Proxy-Prefixe testen.
5. Produktionssettings validieren; DEBUG aus, TLS/Hosts/CSRF/Secrets korrekt.
6. Backups und Restore in separater Testumgebung beschreiben und nach Möglichkeit prüfen.
7. Start-/Stop-/Update-/Rollbackbefehle an tatsächlich vorhandenen Dateien ausrichten.

Keine Server buchen, Domains ändern, SSH-Verbindungen zu produktiven Zielen
herstellen, Secrets anfordern oder Livestreams starten. Dieser Skill bereitet
vor; ein echter Deploymentauftrag bleibt separat erforderlich.

Bericht unterscheidet statisch geprüft, lokal mit Docker geprüft und auf Ubuntu
geprüft. Nicht verfügbare Docker-/Browserwerkzeuge blockieren den Nachweis, nicht
die restliche Implementierung. Sicherheitsfreigaben niemals umgehen.
