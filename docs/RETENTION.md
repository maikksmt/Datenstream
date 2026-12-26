# Aufbewahrung

Fristen stehen im Control Center unter „Aufbewahrung“. **Gelöscht wird nichts, bis ein
Administrator nach einem Probelauf zustimmt.** Ohne Freigabe werden nur Stunden- und
Tageswerte zusätzlich berechnet.

| Daten | Standard | Mindestens |
| --- | --- | --- |
| Messwerte in Originalauflösung | 90 Tage | über dem Abgleichfenster der Quelle |
| Stundenwerte | 730 Tage | wie Messwerte |
| Tageswerte | 3.650 Tage | wie Stundenwerte |
| Importprotokolle | 90 Tage | 7 Tage |
| technische Protokolle | 14 Tage | 1 Tag |
| Änderungsprotokoll | 365 Tage | 30 Tage |
| lokale Testvideos | 7 Tage | 1 Tag, zusätzlich Größengrenze `RECORDINGS_MAX_GB` |

Stationen, Kennwerte und der jeweils letzte Importlauf bleiben immer erhalten.

## Ablauf

1. **Verdichten:** Jeder Berliner Kalendertag wird je Reihe zu Stunden- und Tageswerten mit
   Minimum, Maximum, Mittel, erstem und letztem Wert, Anzahl und Abdeckung zusammengefasst.
2. **Prüfen:** Das Ergebnis wird gegen die Messwerte nachgerechnet. Nur geprüfte Tage sind löschbar.
3. **Probelauf:** zeigt je Datenart Zeilen, ältesten Eintrag und geschätzten Platz. Er gilt 24 Stunden.
4. **Freigeben:** nur mit Bestätigung des Passworts und gültigem Probelauf zu genau diesen Fristen.
   Jede Änderung der Fristen nimmt die Freigabe zurück.
5. **Löschen:** täglich ab 3 Uhr in kleinen Schritten. Treffen für einen Tag Korrekturen ein,
   wird er erst neu verdichtet.

Vor der ersten Freigabe eine geprüfte externe Sicherung abwarten. Kommandozeile:
`manage.py run_retention --dry-run`; ohne den Schalter gilt dieselbe Freigabe wie in der Oberfläche.

Gelöschte Zeilen geben PostgreSQL-Speicher zur Wiederverwendung frei, die Dateien schrumpfen
dadurch nicht unbedingt.
