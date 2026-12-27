# Streaming und YouTube

Stand 2026-12-26: Die Kette vom Browser bis zur Übertragung ist umgesetzt und gegen ein
lokales Testziel geprüft. **Es lief noch keine Übertragung zu YouTube**, auch keine private.
Nachweise stehen in [ACCEPTANCE.md](ACCEPTANCE.md).

## Aufbau

```text
Control Center → Django (Sollzustand, Rechte, Protokoll) → PostgreSQL
                          ↑ meldet sich alle 2 s, holt Aufträge
                       Runner-Container
   Xvfb → Chromium (nur interne Ansicht /stage/run/…) → FFmpeg → RTMPS → YouTube
                                                              └→ RTMP → lokales Testziel
```

- Jede Sitzung hat eigenen Bildschirm, eigenes Browserprofil und eigenen Encoder. Fällt eine
  aus, laufen die anderen weiter.
- Der Runner hat keinen Zugang zu Datenbank, Redis, Docker-Socket oder Verwaltung und keine
  offenen Ports. Er nimmt nur Aufträge mit fester Struktur an, keine Befehle.
- Der Browser darf nur die interne Videoansicht laden. Adressen außerhalb werden gesperrt.
- Eine Sitzung gehört genau einem Runner (Lease mit Ablauf). Nach Verlust der Verbindung
  beendet der Runner seine Prozesse selbst, bevor die Sitzung neu vergeben wird.

## Zustände

| Anzeige | Bedeutung |
| --- | --- |
| live | YouTube bestätigt Sendung **und** Videoempfang, nicht älter als 2 Minuten |
| Vorschau bei YouTube | Video kommt an, die Sendung ist noch nicht öffentlich geschaltet |
| Encoder sendet | Bilder fließen, YouTube bestätigt (noch) keinen Empfang |
| unbestätigt | letzte Bestätigung ist zu alt |
| angehalten | Encoder steht, die Sendung bleibt offen |
| lokaler Test | Aufnahme auf dem eigenen Server, keine Übertragung |

„Encoder“ und „Sendung“ sind getrennt bedienbar: Anhalten, Fortsetzen und Neustarten
betreffen nur den Encoder. „Sendung beenden“ schließt die Übertragung bei YouTube endgültig.

## Video

H.264 High, CBR, Keyframe alle 2 Sekunden, AAC 128 kbit/s Stereo (stille Spur), RTMPS.
Vorgaben: [YouTube-Hilfe](https://support.google.com/youtube/answer/2853702).

Gemessen am 2026-12-26 mit Demo-Daten, Software-Encoding ohne GPU, je Sitzung für Browser und
Encoder zusammen. 100 % entspricht einem Prozessorkern:

| Umgebung | Profil | Bildrate | CPU | Speicher |
| --- | --- | --- | --- | --- |
| x86, Xeon 2,1 GHz, auf 2 Kerne begrenzt | 1080p30, 8.000 kbit/s, superfast | 30,0 | 94 % | 921 MB |
| x86, Xeon 2,1 GHz, auf 2 Kerne begrenzt | 1080p30, 8.000 kbit/s, veryfast | 30,0 | 97 % | 968 MB |
| x86, Xeon 2,1 GHz, auf 2 Kerne begrenzt | 720p30, 4.000 kbit/s, veryfast | 30,0 | 52 % | 783 MB |
| GitHub-Runner ARM64, 4 Kerne, zwei Streams zugleich | 1080p30, 8.000 kbit/s | 30,0 | je 65–67 % | je 870 MB |

Ziel bleibt 1080p30. Bei 720p sind die kleinen Beschriftungen noch lesbar, aber knapp. Welches
Profil auf dem Zielserver dauerhaft läuft, entscheidet die Messung dort. Einen weiteren
parallelen Stream erst freigeben, wenn dafür mindestens ein Kern und 1 GB frei bleiben
(`RUNNER_CAPACITY` und „Höchstens gleichzeitige Streams“ unter System).

## YouTube einmalig einrichten

1. Kanal für Livestreams freischalten. Die erste Freischaltung
   [dauert bis zu 24 Stunden](https://support.google.com/youtube/answer/9228390?hl=de).
2. In der Google Cloud Console ein Projekt anlegen und die **YouTube Data API v3** aktivieren.
3. Unter „Google Auth Platform“ die Zielgruppe wählen. **Nicht „Testing“**: Dort läuft die
   Verbindung [nach sieben Tagen ab](https://support.google.com/cloud/answer/15549945?hl=en).
   - Wird „Personal“ angeboten und gehört das Projekt demselben Google-Konto wie der Kanal:
     diese Art wählen. Sie braucht keine Prüfung und läuft nicht nach sieben Tagen ab.
   - Sonst „External“ wählen und auf **In production** veröffentlichen. Beim Verbinden erscheint
     ein Hinweis auf eine nicht überprüfte App; für das eigene Konto ist das erwartbar.
     Google verlangt dafür unter „Branding“
     [drei öffentliche Links](https://support.google.com/cloud/answer/15549049?hl=en). Datenstream
     liefert sie, sobald `OPERATOR_NAME` und `OPERATOR_CONTACT` in `.env` stehen: `/info/`,
     `/datenschutz/` und `/nutzungsbedingungen/`. Beide Angaben sind dort für jeden lesbar. Die
     Texte sind Vorlagen und keine Rechtsberatung, der Betreiber prüft sie vorher. Kein Logo
     hochladen, es löst eine Prüfung aus.
4. OAuth-Client „Webanwendung“ anlegen. Autorisierte Weiterleitungs-URI genau so eintragen,
   wie sie das Control Center unter „YouTube“ anzeigt:
   `https://DOMAIN/api/control/youtube/callback/`.
5. `GOOGLE_OAUTH_CLIENT_ID` und `GOOGLE_OAUTH_CLIENT_SECRET` nur auf dem Server in `.env`
   eintragen und die Dienste neu starten.
6. Im Control Center als Administrator „Kanal verbinden“, danach „Freischaltung prüfen“. Meldet
   YouTube dabei keine Abweisung, ist das noch kein Beweis: Endgültig zeigt es erst das Anlegen
   einer Sendung. Den Stand nennt [youtube.com/features](https://www.youtube.com/features).

Die Seite „YouTube“ zeigt jeden dieser Schritte mit seinem tatsächlichen Stand.

## Sperren vor dem ersten Start

Nach dem Verbinden ist Schreiben bei YouTube gesperrt. Ein Administrator hebt die Sperre
bewusst auf; damit sind private und nicht gelistete Sendungen möglich. **Öffentliche**
Sendungen brauchen eine eigene, zweite Freigabe je Kanal. Zeitpläne und Dauerbetrieb
benötigen zusätzlich eine Freigabe, die bei Änderungen an Ziel, Titel oder Sichtbarkeit
wieder erlischt.

## Erster echter Test (nur mit ausdrücklicher Freigabe des Inhabers)

1. Lokalen Test starten, Bild und Aufnahme ansehen.
2. Sichtbarkeit „privat“ oder „nicht gelistet“, automatisches Live-Schalten aus.
3. Sendung starten. Erwartet: „Vorschau bei YouTube“, Empfang „gut“.
4. Live schalten, in YouTube Studio Bild und Verzögerung prüfen.
5. Encoder neu starten: Die Sendung bleibt dieselbe. Danach „Sendung beenden“.

## Wiederanlauf

| Ereignis | Verhalten |
| --- | --- |
| Browser oder Encoder stürzt ab, Bild steht, WebGL fällt aus | Neustart in derselben Sitzung nach 5, 10, 20 … höchstens 300 s; Grenze je Profil (Standard 6), danach „fehlgeschlagen“ |
| Server oder Runner startet neu | mit „Dauerbetrieb“ im Profil wird dieselbe Sendung fortgesetzt, höchstens 5-mal in 24 h; ohne diese Einstellung endet die Sitzung als „unterbrochen“ |
| bewusst gestoppt | bleibt gestoppt, auch nach Neustart |
| Sendung bei YouTube beendet | kein stiller Ersatz; nur mit eingeschalteter Regel „Ersatzübertragung“, höchstens 3 in 24 h |
| Autorisierung entzogen | Meldung „neu verbinden“, keine weiteren Versuche |
| Tageskontingent der API erschöpft | Video läuft weiter, Steuerung wartet bis zum Rücksetzen |

Quelldaten altern unabhängig vom Bild: Alte Messwerte sind im Video gekennzeichnet, es wird
nie auf Demo-Daten umgeschaltet.

## Lokal ausprobieren

`make demo-up`, dann `make stream-smoke`: startet zwei Streams gegen das lokale Testziel,
misst sie und prüft die Aufnahmen. Der YouTube-Simulator der Demo ersetzt nur die Gegenstelle;
in Produktion lehnt die Anwendung ihn beim Start ab.
