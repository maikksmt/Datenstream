# Pegelmonitor: Oberfläche und Streamansicht

## Routen und Komposition

`/` listet aktive Dashboards. `/dashboards/pegel/` ist die Bedienansicht,
`/dashboards/pegel/?mode=stream` eine feste 1920x1080-Komposition. Streamansicht
bei Bedarf proportional skalieren; keine responsive Umordnung mitten im Stream.
Direktes Laden/Reload dieser Route muss über den Reverse Proxy funktionieren.

Dunkler, sachlicher Leitstellenstil: links etwa 60 % Karte, rechts Kennzahlen
und Rankings, unten ein 24h-Verlauf der Fokusstation. Fußzeile immer mit Quelle,
Messzeit/Alter, Quellenzustand und Hinweis „Keine amtliche Hochwasserwarnung“.
Keine kleinteiligen Tabellen und keine ausschließlich in Hover-Tooltips versteckten Fakten.
Zeitanzeige und Diagramme deutsch, Europe/Berlin; UTC intern unverändert.

**Umsetzung:** Das Diagramm der Fokusstation steht rechts unten statt über die ganze
Breite, damit die Karte die volle Höhe behält. Sind Backend oder Verbindung ausgefallen,
nennen Kennzahlen, Legende und Ranglisten den Zeitpunkt ihres Stands. Nach einem
Darstellungsfehler lädt sich die Seite nach 15 Sekunden selbst neu.

Anstiegs- und Rückgangsliste samt Anzahlen enthalten nur Pegel, die laut Kennwerten der
Quelle nicht tidebeeinflusst sind. Tidepegel und Pegel mit ungeklärter Zuordnung stehen
getrennt in der Bedienansicht. Die Zuordnung lässt sich je Station in der Verwaltung setzen.

## Pflichtinhalt

Deutschlandumriss und Koordinaten vorhandener W-Stationen, Legende, Anzahl
verfügbarer und frischer Stationen. Regionale Detailauswahl und Station-Fokus,
24h-Änderungen, jüngster gültiger Messwert mit Einheit und tatsächlichem Zeitpunkt.
Fokus rotiert konfigurierbar, standardmäßig alle 30 Sekunden; Karte nicht ständig
neu initialisieren. Ungeeignete Stationen überspringen, aber keine Daten erfinden.
Leere Kataloge/aufbauende Historie verständlich darstellen.

## Zustandsmodell

Farben sind mit Symbol/Text kombiniert. Referenzniveau (unter MNW/zwischen
Referenzen/über MHW/unbekannt) von Aktualität und Quellstörung visuell trennen.
Ein alter „high“-Wert darf nicht wie eine aktuelle Messung erscheinen. „Grün“
bedeutet keinen garantierten gefahrlosen Zustand. Chartlücken unterbrechen die
Kurve; `null` nicht als 0 zeichnen. Tideeinfluss und unbekannte Zuordnung benennen.
Keine flächige Heatmap aus dünn verteilten Punktdaten ohne fachliche Begründung.

Eigene Polling-Defaults: 30 Sekunden, Timeout, Abbruch alter Requests und
exponentieller Backoff bei Fehlern. Keine überlappenden Polls. Reconnect automatisch;
letzte Daten mit sichtbarem Offline-/Altstatus erhalten. Messalter auch während
eines API-Ausfalls weiter aktualisieren. Uhrzeit nie mit Aktualität verwechseln.

## Karte, Assets und Performance

MapLibre zeichnet lokal bereitgestellte freigegebene Geometrien; keine API-Keys
oder externen Tiles als Standardvoraussetzung. Quelle/Stand/Lizenz der Geometrie
in Third-Party-Notices aufnehmen. Landesgrenzen optional, nicht amtliche Genauigkeit
behaupten. Ausgewählte Marker als GeoJSON-/Layer-Daten aktualisieren, nicht als
Tausende React-DOM-Marker. GeoJSON nutzt longitude, latitude.

Schriften lokal bzw. Systemschriften, keine externen Trackingfonts. Chartinstanzen,
Mapinstanzen, Timer und Eventhandler aufräumen. ResizeObserver gezielt verwenden;
keine neue Instanz pro Poll. WebGL-Ausfall zeigt einen verständlichen Kartenfehler,
Kennzahlen und Diagramme bleiben nutzbar. Keine millionenfachen Rohpunkte an ECharts.

## Demo und Bedienung

Demo-Modus ist explizit, eindeutig markiert und vom Live-Store getrennt. Niemals
bei Quellausfall automatisch Beispieldaten als live darstellen. Für deterministische
Screenshots feste Uhr und Fixture-Daten. Bedienansicht mit Tastaturfokus/Labels;
Streamansicht ohne Mausbedienung vollständig verständlich. Reduzierte Animationen
respektieren. Keine blinkenden Gefahreneffekte oder Panikformulierungen.

## Abnahme

Playwright bei 1920x1080 und 2560x1440; außerdem Bedienansicht 1280x800 und 768px
Breite. Kein Scroll-/Textoverflow, keine Console Errors, Quelle/Legende sichtbar.
Screenshot tatsächlich ansehen, nicht nur speichern. Stale/Unknown/Offline/Demo/
Initialimport/Nullwert/WebGL-Fehler testen. Lizenzhinweise bleiben auch im Stream sichtbar.
