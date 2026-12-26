# Vorbereitung für YouTube/OBS

Das MVP liefert eine Browseransicht, **keinen automatisch laufenden Livestream**.
OBS kann später die Streamroute als Browserquelle verwenden. Ein tatsächlicher
Streamstart, Zugang zum YouTube-Konto und Streamschlüssel erfordern einen
separaten Auftrag und vom Anwender eingerichtete Zugangsdaten.

## Umzusetzender Browservertrag

`/dashboards/pegel/?mode=stream`, 1920x1080, ohne nötige Interaktion,
rotierende Fokusstation, zurückhaltende Animationen, verständliche Fehlerzustände.
Permanente Quellen-/Zeit-/Lizenzhinweise. Seitenreload verliert keinen fachlichen
Zustand. Karte, Diagramme und Uhr bleiben über lange Laufzeiten stabil.

## Späterer manueller Test

Browserquelle in OBS einrichten, Bildausschnitt/Schriftgröße kontrollieren und
zuerst lokal aufnehmen. Veraltete Daten, Netzwerkunterbrechung, Browser-Neustart
und Wiederverbindung testen. Keine fremden Logos/Musik und keine eingeblendeten
Adminseiten oder Secrets. OBS-Konfiguration und Aufnahme sind von der Daten-
Ingestion entkoppelt. YouTube-Richtlinien vor Veröffentlichung erneut prüfen.

## Automatisierte Encoder sind ein eigenes Arbeitspaket

FFmpeg rendert nicht einfach eine JavaScript-Dashboard-URL als Videoseite.
Eine spätere Lösung benötigt Browser/Display-Capture und Encoder sowie überwachte
Wiederanläufe. Keine fehlerhaften Beispielbefehle, die HTML als Videoeingabe behandeln.
Nicht Teil des MVP: Headless-X-Server, Hardware-Encoding, 24/7-YouTube-Scheduling
und automatisches Auslösen eines öffentlichen Streams.

Quellen bei konkreter Umsetzung: [OBS](https://obsproject.com/kb/) und
[FFmpeg](https://ffmpeg.org/documentation.html).
