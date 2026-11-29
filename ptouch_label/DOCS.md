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

## Drucker schaltet sich von selbst aus
Der P-touch geht nach einer Weile ohne Benutzung in „Auto-Aus“ und verschwindet dann vom USB.
Per USB-Befehl lässt er sich nicht wieder einschalten (die Ein-Taste ist rein mechanisch), und der
**PT-P700 startet auch nicht von selbst, wenn er wieder Strom bekommt** (getestet). Deshalb:

1. **Auto-Aus im Drucker abschalten (empfohlen):**
   1. Auf <https://support.brother.com> nach „PT-P700“ suchen → *Downloads* → Windows-Version wählen.
   2. *Printer Setting Tool* herunterladen und installieren (ist auch im
      „Vollständigen Treiber- & Softwarepaket“ enthalten). Der Druckertreiber muss installiert sein.
   3. Drucker per USB an den PC, einschalten, Editor-Lite-LED aus.
   4. Printer Setting Tool → PT-P700 wählen → *Geräteeinstellungen* →
      *Automatische Abschaltung* (bei Netzteil) auf *Aus* bzw. den größten Wert stellen → *Übernehmen*.
   5. Drucker wieder an den Raspberry Pi. Die Einstellung bleibt im Drucker gespeichert.
2. **Wachhalten** (experimentell, falls 1. nicht geht): `keep_awake` fragt alle N Minuten den
   Status ab. Ob das den Auto-Aus-Zähler zurücksetzt, ist nicht dokumentiert. Mit einem Wert unter
   der Abschaltzeit ausprobieren.
3. **Schaltbare Steckdose** (`power_switch`) – **beim PT-P700 wirkungslos**, nur für Modelle, die
   bei Strom-an selbst starten. Vor jedem Druck schaltet das Add-on die Entität ein und wartet, bis der
   Drucker am USB antwortet (`power_on_timeout`), mit `power_off_idle` wieder aus.

## Optionen
- `log_level`: `debug` zeigt Details zu jedem Druckauftrag.
- `dry_run`: druckt nicht, sondern simuliert einen Drucker mit 12-mm-Band (zum Ausprobieren).
- `publish_sensor` / `sensor_interval`: legt `sensor.ptouch_band` in Home Assistant an
  (Zustand = eingelegte Bandbreite, Fehlermeldung oder `aus`, Attribute: Bandfarbe, Schriftfarbe, Modell).
- `power_switch`: Entität der Steckdose des Druckers (leer = keine Einschalt-Automatik; beim PT-P700 wirkungslos, s. o.).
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
| POST | `/api/power` | Steckdose schalten: `{"state": "on"}` / `{"state": "off"}` |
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
