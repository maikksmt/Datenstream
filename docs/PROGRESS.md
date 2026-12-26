# Fortschritt und Übergabe

## Aktueller Stand

- Phase: M0 — Development Starter Kit.
- Anwendungscode: nicht implementiert.
- Datenbankmigrationen/Lockfiles/Compose-Laufzeit: noch nicht vorhanden.
- Lokal ausführbar: Kit-Validator, dessen Tests und sichere Dateiübernahmehilfe.
- Kit in `maikksmt/Datenstream` übernommen (2026-12-26, Branch `claude/bold-cannon-9dk422`);
  Zusammenführung nach `main` ist Sache des Inhabers.
- Produktionsdeployment/YouTube-Stream: nicht beauftragt und nicht ausgeführt.

## Nächster konkreter Schritt

Eingerichteten Arbeitsbranch prüfen und als Basis übernehmen. Danach separat
`prompts/01-build-mvp.md` in Claude Code beauftragen. M1 beginnt mit Repositoryanalyse und Kompatibilitätsprüfung. Alle
Meilensteine anhand der tatsächlich vorhandenen Dateien bewerten.

## Meilensteine

| Phase | Status |
| --- | --- |
| M0 | Kit übernommen; Prüfnachweis siehe KIT_VERIFICATION.md |
| M1 | offen |
| M2 | offen |
| M3 | offen |
| M4 | offen |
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
