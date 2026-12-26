# Starter-Kit-Prüfung

Prüfstand: 2026-12-26. Umgebung: Python 3.13.5, Git 2.47.3.

## Tatsächlich ausgeführte Prüfungen

| Prüfung | Ergebnis |
| --- | --- |
| `python3 scripts/validate_starter_kit.py` | bestanden; 61 Pflichtdateien |
| `python3 -m unittest discover -s tests/starter_kit -v` | 20 Tests bestanden, keine übersprungenen Tests |
| Zusätzlicher YAML-/Frontmatter-Parse mit PyYAML | 17 Konfigurationen erfolgreich geparst |
| Kompilierung aller Python-Quelldateien | Syntaxprüfung bestanden |

Die 20 Tests prüfen unter anderem Dateivollständigkeit, lokale Links, JSON,
Skill-/Agent-Verweise, lesenden Reviewer, leere Secret-Felder und gepinnte Actions.
Die Dateiübernahmehilfe wurde in temporären lokalen Git-Repositories geprüft:
Dry Run ohne Änderungen, vollständiges Kopieren, erneuter Lauf nach sauberem
Commit, falsches Remote, uncommittete Dateien und abweichende bestehende Dateien.
Diese Tests verwenden keine GitHub-Netzwerkzugriffe.

Zusätzlicher YAML-Parse ist ein Paket-Erstellungscheck. Die mitgelieferten
Validator-/Testbefehle benötigen selbst keine Drittanbieterpakete. Syntaktisch
korrektes YAML ist noch kein vollständiger Schemanachweis für jeden Dienst.

## Nicht geprüft / noch nicht vorhanden

Keine Django-Anwendung, Paketauflösung, DB-Migrationen, Docker-Integration,
PEGELONLINE-Liveabfrage, tatsächliche Claude-Code-Sitzung, GitHub-Actions-Ausführung,
Ubuntu-Installation oder 24h-Dauerbetrieb. Kein YouTube-Stream gestartet.
Die GitHub-Workflowdatei ist vorbereitet, ein grüner externer Lauf wird nicht behauptet.

Der kitbezogene Nachweis darf bei der späteren Implementierung nicht als
Nachweis für App-Funktionalität verwendet werden. Neue Prüfungen mit Befehlen,
Umgebung, Ergebnissen und verbleibenden Einschränkungen ergänzen.

## iPhone-Ergänzung

Die mobile Variante ergänzt eine Anleitung und einen separaten Importauftrag.
Das Archiv bleibt ein Transportpaket; die Anwendung wird nicht vorzeitig erstellt.
Die vorhandenen 20 Tests und der Validator werden auch für diese Variante erneut
ausgeführt. Der ZIP-Inhalt wird nach erneutem Entpacken nochmals geprüft.
Ein lokaler Git-Transporttest simuliert ZIP-Commit, Übernahme auf einen Arbeitsbranch,
Entfernung des Transport-ZIP und einen Commit der entpackten Dateien; kein GitHub-Push.

## Prüfung nach Übernahme in das Repository

Prüfstand: 2026-12-26. Umgebung: Claude-Code-Cloud-Sitzung, Linux,
Python 3.13.18, Git 2.43.0. Ausgeführt im Repository-Root.

| Prüfung | Ergebnis |
| --- | --- |
| Rekursiver Vergleich mit dem entpackten ZIP direkt nach dem Kopieren | identisch |
| `python3 scripts/validate_starter_kit.py` | bestanden; 61 Pflichtdateien |
| `python3 -m unittest discover -s tests/starter_kit -v` | 20 Tests bestanden, keine übersprungen |
| `git diff --cached --check` | keine Befunde |

Ein GitHub-Actions-Ergebnis ist hier nicht festgehalten. Die oben genannten
Einschränkungen zu Anwendung, Docker, Browser und Ubuntu gelten unverändert.
