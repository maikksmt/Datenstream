# ADR 0003: Lokale Container, Ubuntu und selbst ausgelieferte Basiskarte

Status: akzeptiert für das MVP.

**Entscheidung:** Docker Compose als Referenz für lokalen und späteren Single-
Server-Betrieb. Getrennte lokale/produktive Overlays. Caddy für Reverse Proxy und
TLS, Gunicorn für Django. GitHub für Code/CI, kein GitHub-Pages-Backend.

**Karte:** MapLibre mit lokalen freigegebenen Geometrien als Grundfunktion. Keine
Abhängigkeit von kostenlosen öffentlichen Tiles für einen Dauerstream.

**Folgen:** Für den Grundbetrieb keine laufenden Kartenanbietergebühren oder
API-Keys. Beschaffung/Lizenz/Attribution der Geometrie bleibt ein überprüfbares
Implementierungspaket. Quellen- und Diagrammdaten aktualisieren sich unabhängig
vom statischen Kartenhintergrund. Nicht jedes Asset muss OpenStreetMap sein.
