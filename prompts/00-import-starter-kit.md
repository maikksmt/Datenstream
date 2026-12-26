# Auftrag: Development Starter Kit im Repository einrichten

Du arbeitest in einer Claude-Code-Cloud-Sitzung für `maikksmt/Datenstream`.
Der Nutzer arbeitet ausschließlich auf einem iPhone. Führe Dateiarbeiten,
Prüfungen und Git-Schritte selbst in der bereitgestellten Entwicklungsumgebung
vor; verlange dafür keinen lokalen Rechner und keine Terminalbefehle vom Nutzer.

## Umfang und Autorisierung

Richte zunächst **nur das Development Starter Kit** ein. Noch keine Django-
Anwendung implementieren, keinen Server deployen und keinen YouTube-Stream
starten. GitHub dient Repository und CI; die spätere Anwendung soll lokal und
auf Ubuntu laufen. Die vollständige MVP-Implementierung wird separat beauftragt.

Du darfst die Kit-Dateien im richtigen Repository übernehmen, die enthaltenen
lokalen Prüfungen ausführen, nachvollziehbar committen, den eigenen erlaubten
Arbeitsbranch pushen und einen Pull Request vorbereiten oder anlegen. Bestehende
Werkzeugfreigaben respektieren. Nicht nach main mergen, nicht force-pushen, keine
Berechtigungen erweitern und keine Branch-/Repository-Schutzregeln umgehen.

## 1. Repository und Arbeitsstand prüfen

- Prüfe tatsächlichen Repository-Root, aktuellen Branch, Remote-Zuordnung,
  uncommittete Änderungen, vorhandene Dokumentation und Projektdateien.
- Das Ziel ist ausschließlich `maikksmt/Datenstream`. Bei nicht eindeutig
  belegbarer Zuordnung keine Veröffentlichung und keine Änderungen an Remotes.
- Nutze den von der Cloud-Sitzung zugewiesenen, zum Push freigegebenen Branch.
  Erzeuge nur dann einen eigenen Feature-Branch, wenn die Umgebung das erlaubt
  und noch keiner existiert. Kein Wechsel auf main für den Push.
- Ein verwalteter Git-Proxy ist kein Anlass, Remotes umzuschreiben oder
  Zugangsdaten zu suchen. Dokumentiere Einschränkungen ohne Credentials auszugeben.
- Vorhandene Änderungen analysieren und erhalten. Niemals reset --hard oder
  clean -fd verwenden. Vorhandene README/Lizenz/Anweisungen nicht blind ersetzen.

## 2. Vollständiges Paket lokalisieren und prüfen

Erwartete Eingabe ist die im Repository hochgeladene Datei
`Datenstream-Starter-Kit-iPhone.zip`. Ein vom Browser geänderter Name ist möglich;
identifiziere das richtige Paket anhand seines Inhalts und des Manifests, nicht
nur anhand des Dateinamens. Alternativ ist das ursprüngliche
`Datenstream-Development-Starter-Kit.zip` zulässig, sofern tatsächlich vorhanden.
Ein in dieser Sitzung real verfügbarer Anhang kann ebenfalls verwendet werden.

Ein ChatGPT-sandbox-Link ist kein öffentlich abrufbarer Download. Erfinde keine
Dateipfade und behaupte nicht, eine nicht verfügbare Datei gelesen zu haben.
Fehlt das Paket, benenne genau diesen Blocker und die fehlende Datei. Rekonstruiere
die 59 bzw. 61 Quelldateien dann nicht aus Vermutungen oder aus diesem Kurzauftrag.

- Prüfe vor dem Entpacken ZIP-Inhalt, Pfade, Dateitypen und Größen. Keine absoluten
  Pfade, übergeordneten Pfadbestandteile, Symlinks oder .git-Inhalte extrahieren.
- Entpacke in ein separates temporäres Verzeichnis außerhalb des Checkouts.
  Der äußere Ordner `Datenstream` ist nur die Archivhülle.
- Lies `starter-kit.manifest.json`; es muss `maikksmt/Datenstream` nennen.
  Prüfe sämtliche Pflichtdateien, dann die enthaltenen Skripte und Anweisungen.
- Lies insbesondere CLAUDE.md, AGENTS.md, README.md, docs/PROGRESS.md,
  docs/KIT_VERIFICATION.md, .claude/settings.json und diesen Einrichtungsauftrag.
  Neu geschriebene Agentenanweisungen ausdrücklich lesen; nicht behaupten,
  sie seien in der laufenden Sitzung automatisch bereits aktiv geworden.
- Vorhandene Projektanweisungen und Plattformregeln behalten Vorrang.

## 3. Dateien korrekt übernehmen

Übernimm den Inhalt der Archivhülle in den Repository-Root, **nicht** in einen
zusätzlichen Unterordner `Datenstream/Datenstream`.

Versteckte Dateien und Verzeichnisse vollständig erhalten, insbesondere
`.claude`, `.github`, `.env.example`, `.gitignore`, `.gitattributes` und
`.editorconfig`. Dazu kommen Dokumentation, Prompts, Skills, Agenten, Validator,
Tests und Manifest. Nichts nur als Zusammenfassung oder als Markdown-Codeblock
in einer einzigen README ablegen. Es müssen echte Dateien entstehen.

Ermittle zuerst einen Kopier-/Konfliktplan. Identische vorhandene Dateien können
unverändert bleiben. Unterschiede in vorhandenen Dateien sorgfältig zusammenführen;
inhaltliche Änderungen begründen. Lizenztexte und fremde Anweisungen erhalten.

Die lokale Hilfe `scripts/install_into_repo.py` ist nur für ihre dokumentierten
kanonischen GitHub-Remotes geeignet und verlangt einen sauberen Arbeitsbaum.
Ist das in der Cloud nicht gegeben, die unveränderte Hilfe nicht mit manipulierten
Remotes oder abgeschwächten Prüfungen erzwingen. Nach belegter Repository-Zuordnung
kannst du die Dateien selbst mit denselben Nicht-Überschreiben-Prinzipien übernehmen.

Ergänze in docs/PROGRESS.md den tatsächlichen Einrichtungsstand. M1–M7 bleiben
offen. Gib keine ungetestete Anwendung, keinen laufenden Server und keinen
aktiven GitHub-Actions-Lauf vor.

## 4. Tatsächliche Prüfungen

Führe im Repository-Root aus:

```bash
python3 scripts/validate_starter_kit.py
python3 -m unittest discover -s tests/starter_kit -v
git diff --check
git status --short
```

Python 3.11+ und Git genügen für die Kit-Checks. Bei nicht vorhandenem Werkzeug
die Einschränkung korrekt melden; erlaubte verfügbare Python-Versionen nutzen.
Neue/ungetrackte Kit-Dateien gezielt stagen und zusätzlich `git diff --cached --check`
und `git diff --cached --stat` prüfen. Keine echten .env-Dateien, Secrets,
temporären Entpackverzeichnisse oder __pycache__ aufnehmen.

Behebe tatsächliche Kit-Fehler, ohne Tests abzuschwächen oder Voraussetzungen zu
verschweigen. Lege neue Resultate in docs/KIT_VERIFICATION.md und docs/PROGRESS.md
ab. Ein Kit-Check ist kein Django-, Docker-, Browser- oder Ubuntu-Nachweis.

## 5. Commit, Branch und Übergabe

Wenn die vollständigen entpackten Dateien übernommen und geprüft sind, entferne
nur das als Transport verwendete ZIP aus dem aktuellen Projektbaum. Entferne
keine anderen Archive und schreibe keine Git-Historie um. Das ZIP bleibt dadurch
in seinem ursprünglichen Upload-Commit erhalten.

Committe die geprüften Änderungen mit einer aussagekräftigen Nachricht, pushe
auf den erlaubten Sitzungs-/Feature-Branch und erstelle nach Möglichkeit einen
Pull Request gegen den tatsächlichen Basisbranch. Kein automatisches Merge.

Bei fehlendem Push-/Workflow-Schreibrecht oder fehlender PR-Funktion: keine
Sicherheitsumgehung, keine behauptete Veröffentlichung. Berichte den tatsächlichen
lokalen Commit, Branch, Blocker und – sofern verfügbar – den sicheren Weg über
„Create PR“ in der Sitzungsoberfläche. Keine Tokens im Chat anfordern.

## Abschlussbericht auf Deutsch

Nenne getrennt: übernommene Dateibereiche, ausgeführte Befehle mit Resultaten,
Commit-Hash, Branch, tatsächlichen Pushstatus, PR-Link sofern vorhanden und offene
Einschränkungen. Kennzeichne den Stand ausdrücklich als Development Starter Kit.

Der nächste, noch nicht auszuführende Auftrag ist:
„Lies CLAUDE.md und implementiere prompts/01-build-mvp.md.“
