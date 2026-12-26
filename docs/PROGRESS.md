# Fortschritt und Übergabe

## Aktueller Stand

- Das Starter Kit (M0) ist in `main` enthalten (PRs #1 bis #3, Stand `a65233a`).
- Die Anwendung entsteht auf dem Branch `claude/project-thread-oc30up`, ausgehend von
  diesem `main`. Der frühere Einrichtungsbranch `claude/bold-cannon-9dk422` ist erledigt.
- Produktionsdeployment/YouTube-Stream: nicht beauftragt und nicht ausgeführt.

## Nächster konkreter Schritt

Frontend (M1/M5) auf Basis der vorhandenen API umsetzen.

## Meilensteine

| Phase | Status |
| --- | --- |
| M0 | abgeschlossen und in `main`; siehe KIT_VERIFICATION.md |
| M1 | in Arbeit: Backend, Settings, Lockfile und Compose vorhanden; Frontend offen |
| M2 | umgesetzt, PostgreSQL/PostGIS-Tests bestanden |
| M3 | umgesetzt, Tests ohne Live-API bestanden; echter Import noch offen |
| M4 | umgesetzt, API- und Schematests bestanden |
| M5 | offen |
| M6 | offen |
| M7 | offen |

## Arbeitsprotokoll (bei Implementierung fortschreiben)

Pro Eintrag: Datum und Commit/Branch, erledigte Anforderungen, geänderte Dateien,
exakte Testbefehle, Exitcodes/Ergebnisse, nicht ausgeführte Prüfungen, Blocker und
nächster eng begrenzter Schritt. Niemals eine Planung als erledigt markieren.

### 2026-12-26 — Übernahme des Starter Kits (M0)

- Branch: `claude/bold-cannon-9dk422`; das Repository war zuvor leer (keine Commits).
- Quelle: ZIP als Sitzungsanhang, nicht im Repository. Es war daher kein
  Transport-ZIP aus dem Projektbaum zu entfernen.
- 61 Dateien mit `scripts/install_into_repo.py` konfliktfrei übernommen; danach nur
  `docs/PROGRESS.md` und `docs/KIT_VERIFICATION.md` fortgeschrieben.
- Prüfungen: Validator und 20 Kit-Tests bestanden, siehe
  [KIT_VERIFICATION.md](KIT_VERIFICATION.md).
- Nicht ausgeführt: Anwendung, Docker, Browser, Ubuntu-Deployment und Stream.
- M1–M7 unverändert offen.

### 2026-12-26 — Kit-Test unabhängig vom Action-Hash

- Branch: `claude/bold-cannon-9dk422`; geändert: `tests/starter_kit/test_tools.py`.
- `test_unpinned_action_rejected` ersetzt nun jeden gepinnten Commit-Hash statt
  eines festen Werts. Anlass: Fehlschlag bei der Aktualisierung von `actions/checkout`.
- Prüfungen: Validator und 20 Kit-Tests bestanden, zusätzlich mit simuliertem
  neuem Action-Hash in einer temporären Kopie.
- Keine Anwendungsänderung; M1–M7 unverändert offen.

## Offene Entscheidungen

Exakte kompatible Paket-/Imageversionen, konkrete lokale Karten-Geometriedatei,
Softwarelizenz, spätere Domain/Serverressourcen/Backupziel und Live-Streaming-Zugang.
Die ersten beiden Punkte müssen im MVP geklärt werden; produktive Infrastruktur
wird nicht erfunden oder eigenständig gebucht.
