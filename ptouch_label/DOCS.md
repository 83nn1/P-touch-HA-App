# P-touch Etiketten

Etiketten-Editor für einen per USB angeschlossenen Brother P-touch (entwickelt für den PT-P700,
dieselbe Technik nutzen PT-P750W, PT-E500/E550W, PT-H500 und PT-P710BT).

## Vor dem ersten Start
1. Drucker per USB am Raspberry Pi anschließen und einschalten, Band einlegen.
2. **Editor-Lite-Modus ausschalten:** Editor-Lite-Taste gedrückt halten, bis die grüne LED erlischt.
   Sonst meldet sich der Drucker als USB-Laufwerk statt als Drucker (die App sagt das dann auch).
3. Add-on starten und **Etiketten** in der Seitenleiste öffnen. Oben rechts steht, welcher Drucker
   und welches Band erkannt wurde.

## Bedienung
Die Oberfläche hat vier Bereiche: **Gestalten**, **Vorlagen**, **Verlauf** und **Drucker** (am PC oben, am Handy unten).

- **Etikett** (in *Gestalten*): Bandbreite (automatisch = eingelegtes Band), Länge (leer = so lang wie der Inhalt),
  Rand, Abstand zwischen Blöcken, Ausrichtung, Rahmen, invertiert.
- **Inhalt:** Elemente (Blöcke) liegen nebeneinander auf dem Band, Reihenfolge mit ← →.
  - *Text*: mehrere Zeilen, Schrift, Größe (leer = automatisch so groß wie möglich), fett, kursiv,
    unterstrichen, durchgestrichen, Drehung, invertiert
  - *Barcode*: Code 128, Code 39, EAN-13/8, UPC-A, ITF, ISBN-13, GS1-128
  - *QR-Code*: Text, URL, WLAN-Zugang (`WIFI:T:WPA;S:Netz;P:Passwort;;`)
  - *Bild*: Logo oder Foto (PNG, JPEG, HEIC vom iPhone …), Schwellwert oder Dithering für Fotos
  - *Tabelle*: bis zu 6 Zeilen übereinander (Text, Barcode, QR-Code oder Symbol), mit Linien und
    weiß-auf-schwarz-Zeilen, z. B. für Inventaraufkleber
  - *Symbol*: Drucker, Steckdose, Sicherung, Schneeflocke, Medikament … (Material Design Icons)
  - *Linie*, *Abstand*
- **Vorlagen:** eigene und fertige Vorlagen mit Vorschau, Antippen übernimmt sie. Eigene speicherst du in
  *Gestalten* mit *Speichern*, gelöscht wird mit dem Papierkorb auf der Karte.
- **Platzhalter:** im Textblock unter „Platzhalter einfügen“ aufklappen und antippen, oder tippen: `{date}`, `{time}`, `{datetime}`, `{date:%Y-%m-%d}`, `{date+30}` / `{date+6m:%m/%Y}` (Datum mit Versatz in Tagen, w Wochen, m Monaten, y Jahren), `{weekday}`, `{month}`, `{year}`, `{kw}`, `{cut}` (hier schneiden, Rest wird eigenes Etikett), `{n}` / `{n:03d}`
  (Nummerierung) und eigene Variablen wie `{inhalt}` für Automationen.
- **Nummern:** das Element *Nummern* druckt fortlaufende Etiketten (erste Nummer, Anzahl, Schrittweite, führende
  Nullen, Text davor und danach). Für Nummern in Barcode, QR-Code, Tabelle oder Text dort `{n}` schreiben; das
  Element liefert dann die Werte und lässt sich mit „Als eigenes Element drucken“ ausblenden.
- **Mehrere Symbole:** im Element *Symbol* „Mehrere“ einschalten und die Symbole antippen. Jedes wird ein eigenes
  Etikett. Per API: Symbol `{symbol}` und `"series": [{"symbol": "printer"}, {"symbol": "snowflake"}]`.
- **Textliste:** im Element *Text* unter „Weitere Optionen“ „Jede Zeile ein eigenes Etikett“ einschalten (`|` gibt
  einem Etikett zwei Zeilen, CSV/TXT laden geht auch). Mit mehreren Symbolen daneben gehört Zeile 1 zu Symbol 1 usw.
  In der Vorschau mit ‹ › blättern.
- **Streifen:** Schnitt „Ein Streifen mit Schnittlinien“ druckt alle Etiketten einer Serie am Stück mit
  gestrichelten Linien zum Abschneiden, z. B. Fach-Beschriftungen.
- **Drucken** (am PC rechts, am Handy feste Leiste unten): Anzahl, Schneiden (nach jedem Etikett, Kettendruck spart Band beim
  nächsten Druck, Halbschnitt, nicht schneiden), Spiegeln. Strg+Enter druckt.
- **Kopfzeile:** Bandmuster in echter Farbe mit Breite und Farben des eingelegten Bands; mit
  `power_switch` ein Schalter für die Steckdose (zeigt den Zustand aus HA).
- **Verlauf:** letzte 30 Drucke, mit *Laden* zurück in den Editor, mit dem Papierkorb einzeln löschen oder ganz leeren.
- **Eigene Symbole:** in der Symbolauswahl auf „Hochladen“ tippen oder Dateien hineinziehen (ICO, PNG, JPG, SVG, GIF,
  BMP, WebP, TIFF, HEIC). Am besten wirken klare, einfarbige Symbole; für Fotos ist das Element *Bild* besser.
  Löschen im Bereich *Drucker*. Sie liegen unter `/data/icons` und bleiben bei Updates erhalten.
- **Eigene Schriften:** im Bereich *Drucker* hochladen oder nach `/share/ptouch/fonts` kopieren.

Hinweis: Der Drucker verbraucht vor jedem geschnittenen Etikett ca. 25 mm Band (Abstand Druckkopf ↔
Messer). Kettendruck und mehrere Etiketten in einem Auftrag sparen Band.

## Drucker schaltet sich von selbst aus
Der P-touch geht nach einer Weile ohne Benutzung in „Auto-Aus“ und verschwindet dann vom USB.
Per USB-Befehl lässt er sich nicht einschalten (die Ein-Taste ist rein mechanisch).

### Empfohlen: schaltbare Steckdose + „Automatisch einschalten“
1. **Einmalig im Drucker einstellen**, dass er beim Anlegen von Strom von selbst startet:
   1. Auf <https://support.brother.com> nach „PT-P700“ suchen → *Downloads* → Windows-Version wählen.
   2. *Printer Setting Tool* herunterladen und installieren (auch im
      „Vollständigen Treiber- & Softwarepaket“ enthalten; der Druckertreiber muss installiert sein).
   3. Drucker per USB an den PC, einschalten, Editor-Lite-LED aus.
   4. Printer Setting Tool → *Geräteeinstellungen* → Drucker *Brother PT-P700* → Reiter *Basis* →
      *Stromversorgungseinstellungen*:
      - *Autom. einschalten beim Anschluss des Netzadapters*: **Aktivieren**
      - *Automatische Stromabschaltung bei verbundenem Netzadapter*: nach Wunsch (z. B. *Nie*)
      → *Anwenden*. Die Einstellung bleibt im Drucker gespeichert.
   5. Test: Netzstecker ziehen und wieder einstecken – der Drucker muss von selbst angehen.
2. Schaltbare Steckdose (Zigbee, Shelly, Tasmota …) vor das Netzteil und ihre Entität als
   `power_switch` eintragen, z. B. `switch.etikettendrucker`.
3. Fertig: Vor jedem Druck schaltet das Add-on die Steckdose ein, wartet, bis der Drucker am USB
   antwortet (`power_on_timeout`, Standard 30 s), und druckt dann. Mit `power_off_idle` (Minuten)
   schaltet es die Steckdose nach dem letzten Druck wieder aus – spart Strom und umgeht Auto-Aus.
   Oben in der Oberfläche gibt es zusätzlich einen Schalter für die Steckdose.

Tipp: Die Steckdose immer über das Add-on bzw. HA schalten lassen. Schaltet sich der Drucker per
Auto-Aus ab, während die Steckdose noch an ist, erkennt das Add-on das beim nächsten Druck: Es schaltet
die Steckdose aus und wieder ein, damit der Drucker neu startet.

### Alternativen ohne Steckdose
- *Automatische Stromabschaltung bei verbundenem Netzadapter* im Printer Setting Tool auf *Nie* stellen.
- `keep_awake` (experimentell): fragt alle N Minuten den Status ab. Ob das den Auto-Aus-Zähler
  zurücksetzt, ist nicht dokumentiert.

## Optionen
- `log_level`: `debug` zeigt Details zu jedem Druckauftrag.
- `dry_run`: druckt nicht, sondern simuliert einen Drucker mit 12-mm-Band (zum Ausprobieren).
- `publish_sensor` / `sensor_interval`: legt `sensor.ptouch_band` in Home Assistant an
  (Zustand = eingelegte Bandbreite, Fehlermeldung oder `aus`, Attribute: Bandfarbe, Schriftfarbe, Modell).
- `power_switch`: Entität der Steckdose des Druckers (leer = keine Einschalt-Automatik). Der Drucker
  muss auf automatisches Einschalten bei Netzanschluss eingestellt sein, s. o.
- `power_on_timeout`: Sekunden, die nach dem Einschalten auf den Drucker gewartet wird.
- `power_off_idle`: Minuten nach dem letzten Druck, bis die Steckdose ausgeht (0 = nie).
- `keep_awake`: Minuten zwischen Statusabfragen zum Wachhalten (0 = aus, experimentell).

## API (für rest_command)
Aus Home Assistant erreichbar unter `http://<hostname>:8099` (Hostname auf der Info-Seite des
Add-ons, lokal installiert: `local-ptouch-label`). Alle Antworten sind JSON.

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/api/status` | Drucker, Band, Fehler (`?refresh=1` fragt sofort neu ab) |
| POST | `/api/preview` | Vorschau als PNG (data-URL) + Länge, Warnungen |
| POST | `/api/print` | Drucken |
| GET | `/api/templates` | Vorlagen |
| GET/PUT/DELETE | `/api/templates/<id>` | Vorlage laden/speichern/löschen |
| GET | `/api/power` | Zustand der Steckdose (`on`/`off`), ohne den Drucker abzufragen |
| POST | `/api/power` | Steckdose schalten: `{"state": "on"}` / `{"state": "off"}` |
| DELETE | `/api/history/<id>`, `/api/history` | einen Verlaufseintrag bzw. den ganzen Verlauf löschen |
| GET/POST | `/api/icons` | Symbole auflisten / eigenes hochladen (multipart, Feld `file`) |
| DELETE | `/api/icons/<id>` | eigenes Symbol löschen |
| GET | `/api/fonts`, `/api/meta`, `/api/history` | Schriften, Bandbreiten/Barcodes, Verlauf |

Body für `/api/print` (eins von `text`, `template`, `label`):
```json
{ "template": "gefrierschrank", "variables": { "inhalt": "Gulasch" }, "copies": 2 }
{ "text": "Zeile 1\nZeile 2", "copies": 1 }
{ "label": { "frame": "round", "blocks": [ { "type": "text", "text": "Hallo", "bold": true },
                                           { "type": "qr", "data": "https://example.org" } ] },
  "tape": "auto", "cut": "chain", "numbering": { "start": 1, "count": 10 } }
{ "template": "vorrat", "series": [ { "wert": "Mehl" }, { "wert": "Zucker\nfein" } ], "cut": "chain" }
```
Ein Etikett lässt sich im Editor bauen und als Vorlage speichern; die Vorlage dann per `template`
und `variables` aus Automationen drucken.
