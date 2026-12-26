# Starter-Kit in das Repository übernehmen

Diese Anleitung betrifft das **Entwicklungspaket**, nicht den Start der späteren
Webanwendung. Die Übernahmehilfe kopiert Dateien, führt aber keinen Commit,
Push, Download oder Deployment aus. Sie benötigt Python 3.11+ und Git.

## Ohne lokalen Computer

Für die Einrichtung ausschließlich mit dem iPhone siehe
[START-HIER-IPHONE.md](START-HIER-IPHONE.md). Dort übernimmt Claude Code in einer
Cloud-Sitzung die Dateien. Die folgenden Shell-Befehle sind nur die lokale Alternative.

## Empfohlener Weg: getrennt entpacken und in einen sauberen Checkout kopieren

Das ZIP in einen beliebigen Ordner entpacken. Es enthält einen Ordner `Datenstream`.
Im folgenden Beispiel liegt dieser unter `/pfad/zum/kit/Datenstream`.
Den tatsächlichen Pfad selbst einsetzen; unter Windows vorzugsweise WSL2 verwenden.

```bash
git clone https://github.com/maikksmt/Datenstream.git Datenstream-repo
python3 /pfad/zum/kit/Datenstream/scripts/install_into_repo.py Datenstream-repo
```

Der erste Aufruf ist ausschließlich ein **Dry Run**. Das Skript kontrolliert das
Zielrepository, dessen `origin`, einen sauberen Arbeitsbaum und Dateikonflikte.
Es überschreibt keine unterschiedlichen vorhandenen Dateien.

```bash
python3 /pfad/zum/kit/Datenstream/scripts/install_into_repo.py Datenstream-repo --apply
cd Datenstream-repo
python3 scripts/validate_starter_kit.py
python3 -m unittest discover -s tests/starter_kit -v
git status --short
git add .
git diff --cached --stat
git commit -m "docs: add DatenStream development starter kit"
git push -u origin HEAD
```

Vor `git add .` sicherstellen, dass nur die beabsichtigten Kit-Dateien vorhanden
sind. `HEAD` pusht den tatsächlich ausgecheckten Branch; er muss nicht blind in
`main` umbenannt werden. Auf einem bereits befüllten Repository zuerst einen
Feature-Branch anlegen und anschließend einen Pull Request erstellen. Ein
frisch erstelltes, noch leeres Repository benötigt zunächst einen ersten Commit;
der obige Ablauf erzeugt ihn lokal.

Bei fehlenden Git-Benutzerdaten `user.name` und `user.email` selbst passend
konfigurieren. Für den Push ist eine eigene gültige GitHub-Anmeldung erforderlich;
keine Tokens in Befehle, Dateien, Chats oder das Repository schreiben.

## Bereits vorhandener Checkout

Den Checkout-Pfad als Ziel übergeben. Bei uncommitteten Änderungen oder
abweichenden Dateien bricht die Hilfe ab. Änderungen zuerst prüfen und manuell
zusammenführen; nicht mit `reset --hard`, `clean -fd` oder Force-Push umgehen.

## Danach

[README.md](README.md) beschreibt den Start mit Claude Code.
[Der Implementierungsauftrag](prompts/01-build-mvp.md) fordert die tatsächliche
Anwendung einschließlich lokaler Startbarkeit und Ubuntu-Vorbereitung an.
