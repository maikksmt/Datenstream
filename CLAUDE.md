@AGENTS.md

# Claude Code: Projekteinstieg

Arbeite im Root des Repositorys `maikksmt/Datenstream`. Lies zuerst
[README.md](README.md), [docs/PROGRESS.md](docs/PROGRESS.md) und den ausdrücklich
beauftragten Prompt. Der vollständige MVP-Auftrag ist
[prompts/01-build-mvp.md](prompts/01-build-mvp.md), der Ausbau zur Betriebsplattform
[prompts/04-control-center.md](prompts/04-control-center.md) und
[prompts/05-oracle-betrieb.md](prompts/05-oracle-betrieb.md).

## Verbindliche Referenzen nach Bedarf

- Architektur: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Datenimport: [docs/PEGELONLINE.md](docs/PEGELONLINE.md)
- API: [docs/API_SPECIFICATION.md](docs/API_SPECIFICATION.md)
- Dashboard: [docs/DASHBOARD_SPECIFICATION.md](docs/DASHBOARD_SPECIFICATION.md)
- Tests: [docs/TESTING.md](docs/TESTING.md)
- Arbeitsablauf: [docs/AGENT_WORKFLOW.md](docs/AGENT_WORKFLOW.md)

## Lokale Erweiterungen

Sechs Skills unter `.claude/skills/`, vier Subagents unter `.claude/agents/`.
Lade nur passende Skills. Der Reviewer hat ausschließlich lesende Werkzeuge
und darf keine ausgeführten Tests behaupten, die er nur aus einem Bericht kennt.
Die Unteragenten müssen AGENTS.md und die betroffenen Spezifikationen selbst lesen.

Projektregeln liegen in `.claude/rules/`. Es gibt keine verpflichtenden externen
Plugins, MCP-Server oder automatisch ausführenden Hooks. Werkzeugberechtigungen
nicht erweitern, nur um autonom erscheinen zu können. Nutzerfreigaben respektieren.

## Aktuell mögliche Prüfungen

```bash
python3 scripts/validate_starter_kit.py
python3 -m unittest discover -s tests/starter_kit -v
make lint && make test            # Backend, benötigt Docker
make frontend-test                # Frontend, benötigt Node
make runner-test && make scripts-test
make stream-smoke                 # zwei echte Streams gegen das lokale Testziel
make e2e                          # Browser gegen die Demo
```

Nach API-Änderungen `make api-types` ausführen. Weitere Befehle erst als vorhanden
dokumentieren, wenn sie implementiert und geprüft sind.
