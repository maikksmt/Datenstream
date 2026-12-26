# Claude Code, Skills und Agenten

## Einstieg und Fortschritt

Im Repository-Root starten. `CLAUDE.md` importiert `AGENTS.md`, damit die gemeinsame
Regelbasis auch in Umgebungen ohne direkte AGENTS-Unterstützung geladen wird.
[Build-Auftrag](../prompts/01-build-mvp.md) setzt M1–M7 um;
[Fortsetzen](../prompts/02-resume.md) liest zuerst den belegten Fortschritt;
[Abnahme](../prompts/03-review.md) prüft unabhängig.

Offizielle Formate: [Memory](https://code.claude.com/docs/en/memory),
[Skills](https://code.claude.com/docs/en/skills),
[Subagents](https://code.claude.com/docs/en/sub-agents),
[Settings](https://code.claude.com/docs/en/settings).

## Mitgelieferte Skills

| Skill | Einsatz |
| --- | --- |
| project-architecture | Modulgrenzen, Abhängigkeiten, ADRs |
| django-api | Modelle, Services, DRF, Admin und Migrationen |
| pegelonline-integration | Quelle, Zeitreihen, Cursors, Korrekturen |
| dashboard-design | MapLibre/ECharts, TV-Layout, Datenzustände |
| testing-quality | Tests, Verifikation und ehrliche Ergebnisse |
| deployment-readiness | lokale/Produktionskonfiguration vorbereiten, nicht deployen |

Projektlokale Skills können bei passender Aufgabe automatisch oder explizit über
ihren Skillnamen aufgerufen werden. Keine Skilldatei erteilt pauschale Shell-
Freigaben. Der Name ist ein Arbeitsablauf, keine Zusicherung, dass eine geprüfte
Implementierung bereits existiert.

## Vier Subagents

`software-architect`: lesende Analyse und Entscheidungen.
`backend-developer`: Backend/Import/Tests innerhalb zugewiesener Dateien.
`frontend-developer`: UI und Browserprüfungen innerhalb zugewiesener Dateien.
`code-reviewer`: ausschließlich lesende Befunde; Ausführung von Tests delegiert
an den Hauptagenten. Angegebene Skills werden gezielt geladen.

Hauptagent koordiniert, überprüft Ergebnisse und integriert. Kein pauschales
Aufspalten einer leeren Codebasis auf viele konkurrierende Agenten. Gemeinsame
Dateien/Migrationen und Lockfiles seriell bearbeiten. Subagenten sind Hilfen,
keine zusätzliche Rechteebene zur Umgehung von Freigaben.

## Externe Skills/MCP optional

Keine Fremdplugins automatisch installiert. Bei Bedarf offizielle Anthropic-
Design-/Test-Skills prüfen, Herkunft/Lizenz/Version lesen und per Commit fixieren.
Kein Drittanbieter-Skill ist Voraussetzung für das MVP. Context-/Dokumentations-
MCP ersetzt weder Versionsprüfung noch offizielle Quellen. Keine unüberprüften
Hooks, Telemetrie-Zugriffe, Shell-Skripte oder globalen Konfigurationsänderungen.

## Autonom, aber nachweisbar

Kleine Aufgabe -> bestehender Code -> passende Doku -> Test -> Implementierung ->
Testlauf -> Review -> Fortschritt -> nächste Aufgabe. Nur bei echten Blockern
oder fehlender Autorisierung pausieren. Fehlt Docker, dennoch statische Arbeiten
und mögliche Tests durchführen; Containerprüfung bleibt explizit offen.

`settings.json` enthält bewusst keine automatischen Hooks und keine umfangreichen
Allow-Regeln. Lokale Berechtigungen bleiben persönlich und werden nicht committet.
Die tatsächliche Skill-/Agentenerkennung in der verwendeten Claude-Code-Version
beim ersten Start prüfen; statischer Kit-Check allein kann das nicht nachweisen.
