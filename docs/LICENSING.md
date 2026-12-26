# Software-, Daten- und Assetlizenzen

## Software: Apache License 2.0

Der Inhaber hat die Auswahl am 26. Dezember 2026 beauftragt. Der Anwendungscode steht unter
der [Apache License 2.0](../LICENSE), der Urhebervermerk in [NOTICE](../NOTICE). Gründe: Sie
erlaubt Nutzung, Änderung und Betrieb, verlangt die Beibehaltung der Hinweise, enthält eine
Patentlizenz und einen Haftungsausschluss und passt zu allen direkt eingebundenen
Bibliotheken. Wer abgeleitete Dienste zur Offenlegung verpflichten möchte, bräuchte
stattdessen die AGPL-3.0; ein solcher Wechsel gilt nur für künftige Fassungen.

FFmpeg, Chromium, Redis und MediaMTX laufen als eigenständige Programme in Containern und
behalten ihre eigenen Lizenzen. Sie werden durch diese Entscheidung nicht umlizenziert.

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
