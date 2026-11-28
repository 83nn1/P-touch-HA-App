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
- **Etikett:** Bandbreite (automatisch = eingelegtes Band), Länge (0 = so lang wie der Inhalt),
  Rand, Abstand zwischen Blöcken, Ausrichtung, Rahmen, invertiert.
- **Inhalt:** Blöcke liegen nebeneinander auf dem Band, Reihenfolge mit ← →.
  - *Text*: mehrere Zeilen, Schrift, Größe (0 = automatisch so groß wie möglich), fett, kursiv,
    unterstrichen, durchgestrichen, Drehung, invertiert
  - *Barcode*: Code 128, Code 39, EAN-13/8, UPC-A, ITF, ISBN-13, GS1-128
  - *QR-Code*: Text, URL, WLAN-Zugang (`WIFI:T:WPA;S:Netz;P:Passwort;;`)
  - *Bild*: Logo oder Symbol (PNG/JPG), Schwellwert oder Dithering für Fotos
  - *Linie*, *Abstand*
- **Platzhalter:** `{date}`, `{time}`, `{datetime}`, `{date:%Y-%m-%d}`, `{n}` / `{n:03d}`
  (Nummerierung) und eigene Variablen wie `{inhalt}` für Automationen.
- **Drucken:** Anzahl, Nummerierung, Schneiden (nach jedem Etikett, Kettendruck spart Band beim
  nächsten Druck, Halbschnitt, nicht schneiden), Spiegeln. Strg+Enter druckt.
- **Vorlagen:** Speichern/Laden/Löschen oben im Bereich *Etikett*.
- **Eigene Schriften:** unter *Drucker & Schriften* hochladen oder nach `/share/ptouch/fonts` kopieren.

Hinweis: Der Drucker verbraucht vor jedem geschnittenen Etikett ca. 25 mm Band (Abstand Druckkopf ↔
Messer). Kettendruck und mehrere Etiketten in einem Auftrag sparen Band.

## Optionen
- `log_level`: `debug` zeigt Details zu jedem Druckauftrag.
- `dry_run`: druckt nicht, sondern simuliert einen Drucker mit 12-mm-Band (zum Ausprobieren).
- `publish_sensor` / `sensor_interval`: legt `sensor.ptouch_band` in Home Assistant an
  (Zustand = eingelegte Bandbreite oder Fehlermeldung, Attribute: Bandfarbe, Schriftfarbe, Modell).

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
| GET | `/api/fonts`, `/api/meta`, `/api/history` | Schriften, Bandbreiten/Barcodes, Verlauf |

Body für `/api/print` (eins von `text`, `template`, `label`):
```json
{ "template": "gefrierschrank", "variables": { "inhalt": "Gulasch" }, "copies": 2 }
{ "text": "Zeile 1\nZeile 2", "copies": 1 }
{ "label": { "frame": "round", "blocks": [ { "type": "text", "text": "Hallo", "bold": true },
                                           { "type": "qr", "data": "https://example.org" } ] },
  "tape": "auto", "cut": "chain", "numbering": { "start": 1, "count": 10 } }
```
Ein Etikett lässt sich im Editor bauen und als Vorlage speichern; die Vorlage dann per `template`
und `variables` aus Automationen drucken.
