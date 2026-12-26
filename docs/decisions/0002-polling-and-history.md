# ADR 0002: Polling plus vollständiger Historienabgleich

Status: akzeptiert für das MVP.

**Entscheidung:** Browser pollt die eigene API. Backend nutzt Sammelabrufe aktueller
Werte plus zeitfensterbasierte Historienabrufe mit eigenem Cursor und Überlappung.
PostgreSQL-Unique-Constraints und Revisionen sichern Wiederholungen/Korrekturen.

**Grund:** Ein aktueller Wert pro Fünf-Minuten-Abruf verliert schnellere Messungen
und erkennt rückwirkende Korrekturen nicht. Ein Maximalzeitstempel beweist keine
Lückenfreiheit. WebSockets ändern nichts an der Upstream-Veröffentlichungsfrequenz.

**Folgen:** Begrenztes eigenes Abrufbudget, initialer Historienaufbau und sichtbar
fehlende Daten. Letzte Werte bleiben bei Quellausfall verfügbar, aber werden alt.
Die Quelle garantiert nicht beliebig lange rückwirkende Nachlieferbarkeit.
