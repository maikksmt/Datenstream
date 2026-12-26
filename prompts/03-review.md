# Auftrag: unabhängige MVP-Abnahme

Lies CLAUDE.md/AGENTS.md und die Muss-Anforderungen R01–R16. Prüfe den tatsächlichen
Code und relevante Diffs, keine alleinige Selbstbeschreibung. Beginne lesend.
Nutze den code-reviewer für unabhängige Befunde; er besitzt keine Shell.
Der Hauptagent führt notwendige lokale Tests selbst aus, soweit autorisiert.

Bewerte besonders: historische Zwischenwerte und Korrekturen, Cursorsemantik,
Dubletten/Parallelität, Messzeit versus Importzeit, Null/Unknown/Stale, Tide-
Einfluss, Warnsemantik, Rechte/SSRF/Secrets, reale Geometrie und Attribution,
Poll-/Timer-Cleanup, Compose-Portfreigaben, einmalige Migration und genau ein Beat.

Prüfe README-Quickstart auf einem frischen Teststand, wenn Werkzeuge verfügbar.
Keine Produktionsänderungen, öffentlichen Streams oder destruktiven Resets.
Kit-CI-Erfolg ist kein App-Nachweis. Fehlende Integrationstests benennen.

Liefere priorisierte konkrete Befunde mit Datei und Auswirkung, danach eine
Anforderungsmatrix bestanden/fehlgeschlagen/nicht geprüft. Testbefehle und
Ergebnisse zitieren, keine ungeprüften Dauerbetriebsbehauptungen. Änderungen nur
nach ausdrücklichem Reparaturauftrag; keine automatische Merge-/Releasefreigabe.
