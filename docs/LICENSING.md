# Software-, Daten- und Assetlizenzen

## Softwareentscheidung offen

Das Repository enthält absichtlich keine pauschale `LICENSE`, solange der Inhaber
keine Softwarelizenz gewählt hat. Ein öffentliches Repository ist nicht automatisch
unter MIT/Apache/GPL freigegeben. Keine vorhandene Lizenz ersetzen und keine
Drittanbietertexte als eigene ausgeben. Vor externer Distribution/Beiträgen eine
passende Lizenzentscheidung treffen.

## Daten getrennt behandeln

PEGELONLINE verweist auf DL-DE-Zero-2.0; maßgeblich sind die offiziellen
[Nutzungsbedingungen](https://pegelonline.wsv.de/gast/nutzungsbedingungen).
Der Lizenzstatus von Anwendungscode, hydrologischen Daten und Kartenassets ist
getrennt zu dokumentieren. Angaben zu fremden Daten sind keine eigene Rechtsberatung.

## Assetregister während der Implementierung

Für jedes eingebundene Asset/Datenset: Name, Originalquelle, Download-/Versionsstand,
Lizenz, erforderliche Attribution, Prüfsumme, Bearbeitungsschritte. Insbesondere
Kartenumrisse, Bundesländer, Gewässerlinien, Schriftarten und Icons erfassen.
Das Register steht in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

Abhängigkeiten im Lockfile allein liefern nicht alle darstellungsbezogenen
Lizenzhinweise. `THIRD_PARTY_NOTICES.md` bei jedem neuen Asset pflegen. Nie durch deaktivierte Attribution optisch „sauberer“ werden.
