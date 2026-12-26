# Datenquellen und Rechte

## Aktiv für das MVP

**PEGELONLINE**, Datenangebot der Wasserstraßen- und Schifffahrtsverwaltung,
betrieben durch ITZBund. Zweck: Stationskatalog, aktuelle Wasserstände, Rohdaten-
Zeitfenster, Referenzwerte. Abdeckung: Binnen- und Küstenpegel an
Bundeswasserstraßen; kein vollständiges deutsches Hochwassermessnetz.
Offizielle Nutzungsbedingungen nennen DL-DE-Zero-2.0 und weisen auf fehlende
Gewähr für Aktualität, Richtigkeit und Vollständigkeit hin. Quellen:
[Webservices](https://pegelonline.wsv.de/webservice/ueberblick),
[Nutzungsbedingungen](https://pegelonline.wsv.de/gast/nutzungsbedingungen).

Quellenname und Abruf-/Messzeit werden unabhängig von Mindestlizenzpflichten
sichtbar geführt. Logos, Screenshots fremder Portale und Kartenstile nicht
ungeprüft übernehmen. Das eigene Dashboard ist kein amtliches Warnangebot.

## Kartenbasiskarte

Lokal ausgelieferte, vereinfachte Landesflächen und Grenzen aus BKG VG2500 (Stand
31.12.2025, dl-de/by-2-0). Prüfsumme, Bearbeitung und Quellenvermerk:
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md). Die Karte lädt keine Kacheln,
Schriften oder Stile von fremden Servern.

Keine stillschweigende Nutzung öffentlicher OSM-Tiles für 24/7-Video. Renderer,
Geodaten, Tiles, Schriftarten und Symbole haben getrennte Nutzungsbedingungen.
Nicht auf einen externen Tile-Dienst als Laufzeitvoraussetzung bauen. Eine Karte
muss auch nach Wegfall dieses Dienstes Daten und Quellenhinweise darstellen können.

## Künftige Module, nicht implementieren

DWD/Wetter, SMARD/Energie und UBA/Luftqualität sind fachliche Erweiterungskandidaten.
Vor Integration jeweils eine neue Quellenprüfung durchführen. Alte Aussagen aus
Planungsgesprächen sind kein API- oder Lizenzvertrag.

## Pflichtfelder je neuer Quelle

Betreiber, offizielle Dokumentation, API-Version, Lizenz-URL und Datenstand;
kommerzieller Darstellungszweck, geografische/zeitliche Abdeckung; Messintervall
und Veröffentlichungsverzug getrennt; Authentifizierung, Quoten, Caching;
Fehler-/Korrektursemanik, Quellenangabe, Retention und erlaubte Weitergabe.
Unsicherheiten blockieren die öffentliche Veröffentlichung der betroffenen Daten,
nicht die Entwicklung mit klar gekennzeichneten Test-Fixtures.
