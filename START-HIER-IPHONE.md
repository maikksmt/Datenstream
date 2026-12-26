# Datenstream: Einrichtung nur mit dem iPhone

Stand der Anleitung: 26. Dezember 2026.

## Was du erhältst

`Datenstream-Starter-Kit-iPhone.zip` enthält das vollständige Development Starter
Kit mit 61 Dateien. Es enthält Anforderungen, Django-/DRF-Architektur,
PEGELONLINE-Spezifikation, API-/Dashboard-Entwurf, lokale und Ubuntu-Betriebsvorgaben,
sechs Agent Skills, vier Subagents, Regeln, Tests und Implementierungsaufträge.
**Noch keine ausführbare Django-Anwendung.**

Das ZIP dient zunächst nur als Transportdatei. Claude Code entpackt es später
in seiner Cloud-Umgebung, prüft die Inhalte und übernimmt die echten Dateien.
Du brauchst weder ein Terminal auf dem iPhone noch einen eingeschalteten PC.
Voraussetzung ist ein Claude-Konto mit Zugriff auf Claude-Code-Cloud-Sitzungen
und eine autorisierte GitHub-Verbindung zu deinem Repository [1][2].

## Schritt 1 — ZIP in der Dateien-App speichern

Lade `Datenstream-Starter-Kit-iPhone.zip` aus dem Chat herunter. Speichere es über
die angebotene Teilen-/Speicherfunktion in der Dateien-App, zum Beispiel unter
„Downloads“. **Für den folgenden Weg nicht entpacken.** Geladene Dateien
findest du je nach Safari-Einstellung unter iCloud Drive oder „Auf meinem iPhone“ [4].

Falls iOS bereits einen Ordner entpackt hat, nutze weiterhin die ursprüngliche
ZIP-Datei. Einzelne Ordner manuell zu übertragen ist hier unnötig.

## Schritt 2 — ZIP über GitHub hochladen

Öffne in Safari das Repository:

https://github.com/maikksmt/Datenstream

Melde dich bei GitHub an. Bei einer vorhandenen Dateiliste wähle
**Add file → Upload files → choose your files** und wähle das ZIP aus der
Dateien-App. Bei einem noch leeren Repository kann der Einstieg stattdessen
**uploading an existing file** im Einrichtungsbereich heißen. Die Schaltflächen
können je nach Sprache und mobiler Ansicht abweichen; gegebenenfalls die
Desktop-Ansicht im Browser verwenden [3].

Lade genau das ZIP in die oberste Repository-Ebene hoch. Commit-Nachricht:

```text
chore: upload development starter kit for initialization
```

Bei einem noch leeren Repository entsteht damit der erste Commit. Bei einem
bereits befüllten oder geschützten Repository die angebotene Branch-/PR-Funktion
nutzen und die Regeln nicht umgehen. Merke dir den Branch, auf dem das ZIP
wirklich liegt; diesen wählst du anschließend in Claude Code aus.

GitHub entpackt das Archiv in diesem Ablauf nicht: Vorerst siehst du die ZIP-Datei.
Die einzelnen Projektdateien stellt anschließend Claude Code her.

## Schritt 3 — Claude Code als Cloud-Sitzung öffnen

Öffne die Claude-App und den Bereich **Code** oder im Browser:

https://claude.ai/code

Verbinde GitHub im dort angebotenen Autorisierungsablauf. Gib der Claude-GitHub-App
nur den erforderlichen Zugriff auf `maikksmt/Datenstream`. Eine bereits bestehende
ChatGPT-GitHub-Verbindung ersetzt diese Claude-Verbindung nicht [2].

Wähle `maikksmt/Datenstream` und den Branch mit dem hochgeladenen ZIP aus. Folge
gegebenenfalls der angebotenen Einrichtung einer Cloud-Umgebung. Starte eine
**Cloud-Sitzung**, nicht Remote Control: Remote Control benötigt einen laufenden
Rechner mit Claude Code, die Cloud-Sitzung nicht [1][2].

Wähle einen Modus, der Änderungen erlaubt, nicht ausschließlich Plan. Notwendige
Werkzeugfreigaben sorgfältig bestätigen; Schutzmechanismen nicht deaktivieren.
Fehlt der Bereich Code, Zugriff/Tarif und mögliche Organisationsbeschränkungen
prüfen. Es ist nicht erforderlich, Zugangsdaten in den Auftrag einzufügen [1].

## Schritt 4 — Diesen Auftrag senden

```text
Richte im Repository maikksmt/Datenstream zunächst nur das Development
Starter Kit ein, noch nicht die Django-Anwendung.

Im Repository liegt Datenstream-Starter-Kit-iPhone.zip. Prüfe zuerst den
Repository-Stand und den ZIP-Inhalt. Entpacke das Paket sicher in ein temporäres
Verzeichnis außerhalb des Checkouts. Lies dort
Datenstream/prompts/00-import-starter-kit.md und führe diesen Auftrag aus.

Übernimm alle Dateien einschließlich .claude und .github in den Repository-Root,
nicht in einen zusätzlichen Datenstream-Unterordner. Erhalte vorhandene
Änderungen. Prüfe das Manifest und führe Validator sowie Starter-Kit-Tests aus.

Entferne das Transport-ZIP erst nach erfolgreicher Übernahme aus dem aktuellen
Projektbaum. Committe und pushe auf den erlaubten Sitzungs-/Feature-Branch und
erstelle nach Möglichkeit einen Pull Request. Kein automatisches Merge, kein
Force-Push und kein Deployment. Respektiere bestehende Werkzeugfreigaben.

Berichte tatsächliche Testergebnisse, Commit, Branch und PR-Link. Falls das ZIP
oder Schreibrechte fehlen, benenne den konkreten Blocker, statt Erfolg zu melden.
```

Der vollständige Auftrag steckt bereits im ZIP unter
`prompts/00-import-starter-kit.md`. Ein zusätzlicher ZIP-Anhang in Claude ist
bei diesem Ablauf nicht nötig. ChatGPT-sandbox-Links können nicht einfach als
öffentliche Download-URLs an Claude weitergegeben werden.

## Schritt 5 — Ergebnis prüfen

Claude soll die Kit-Dateien auf einem Arbeitsbranch veröffentlichen. Prüfe den
Diff, den Testbericht und den Pull Request. Falls Claude nur den Branch gepusht
hat, bietet die Code-Oberfläche nach Verfügbarkeit **Create PR** an [2].

Erwartete Dateien direkt im Repository: `CLAUDE.md`, `AGENTS.md`, `README.md`,
`starter-kit.manifest.json`, `.claude/`, `.github/`, `docs/`, `prompts/`, `scripts/`
und `tests/`. Nicht nur ein ZIP und nicht nur eine Zusammenfassung.

Die Einrichtung ist erst veröffentlicht, wenn der tatsächliche Push bestätigt
ist. Ein Pull Request ist noch nicht mit main zusammengeführt. Prüfe und merge
ihn selbst, bevor du den nächsten Auftrag von main aus startest. Alternativ
müsste eine nächste Sitzung ausdrücklich auf dem eingerichteten Arbeitsbranch
starten. Berechtigungsfehler sind keine erfolgreichen Uploads.

## Später: Anwendung implementieren

Nach Übernahme des Kits startet ein **separater** Auftrag die Entwicklung:

```text
Lies CLAUDE.md, AGENTS.md und docs/PROGRESS.md. Implementiere anschließend
prompts/01-build-mvp.md. Analysiere zuerst den aktuellen Repository-Code und
prüfe die offiziellen Dokumentationen der verwendeten Versionen. Arbeite auf
dem erlaubten Sitzungs-/Feature-Branch mit Tests, Commits und tatsächlichem
Fortschrittsbericht. Ziel: lokal startbares Django-/DRF-Dashboard für PEGELONLINE,
modular erweiterbar und für späteres Ubuntu-Deployment vorbereitet.
Kein produktives Deployment, kein Streamstart und kein automatisches Merge.
```

Auch diese Entwicklung kann in einer geeigneten Cloud-Sitzung laufen. Ob dort
alle Docker-/Browser-/Datenbanktests möglich sind, muss Claude tatsächlich prüfen.
Nicht verfügbare Testumgebungen müssen als offene Nachweise dokumentiert bleiben.
Die Entwicklungs-Cloud ist kein zugesagter Dauerhost für dein späteres Dashboard.

## Bei Problemen

- **ZIP fehlt in Claude:** Prüfe den in der Sitzung ausgewählten Branch und ob
  der Upload-Commit wirklich gespeichert wurde. Ein Download auf deinem iPhone
  allein stellt Claude die Datei nicht bereit.
- **Repository fehlt:** Claude-GitHub-Autorisierung und Repository-Freigabe prüfen.
  Nicht auf einen normalen Claude-Chat ohne Code-Umgebung ausweichen [2].
- **Push oder Workflow-Änderung abgelehnt:** Fehler und lokalen Arbeitsstand
  sichern lassen. Die nötige App-Berechtigung im offiziellen Dialog prüfen;
  keine Tokens senden und keine Sicherheitsregeln umgehen [2].
- **Nur ein Plan geliefert:** Auf den Einrichtungsauftrag verweisen und ausdrücklich
  die echte Dateiübernahme, Prüfungen und Veröffentlichung des Arbeitsbranches
  verlangen. Die Django-Anwendung bleibt bis zum separaten Auftrag außerhalb
  des ersten Schritts.

## Offizielle Quellen

[1] Anthropic: Claude Code on mobile
https://code.claude.com/docs/en/mobile

[2] Anthropic: Get started with Claude Code in the cloud
https://code.claude.com/docs/en/web-quickstart

[3] GitHub: Adding a file to a repository
https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository

[4] Apple: Downloads auf dem iPhone oder iPad finden; Safari-Downloadspeicherort
https://support.apple.com/de-de/102440
https://support.apple.com/de-de/guide/iphone/iphb3100d149/ios

Die Beschreibungen wurden für diese Anleitung gelesen. Eine praktische
Durchführung auf deinem iPhone, in deinem Claude-Konto oder ein Push in dein
GitHub-Repository wurde hier nicht vorgenommen.
