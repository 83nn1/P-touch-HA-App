# Changelog

## 0.7.1
- **Elementleiste direkt unter der Vorschau**
- **Umschalter „Ein Etikett / Jede Zeile eins / Nummern“ entfernt.** Stattdessen:
  - *Nummern* ist ein eigenes Element mit erster Nummer, Anzahl, Schrittweite, führenden Nullen und Text davor/danach.
    Steht `{n}` schon in Text, Barcode, QR-Code oder Tabelle, liefert es nur die Werte dafür
  - *Symbol* hat einen Schalter „Mehrere“
  - Textlisten gibt es weiter im Element *Text* unter „Weitere Optionen“: „Jede Zeile ein eigenes Etikett“
- Vorlagen merken sich jetzt auch Listen, mehrere Symbole und Nummern; Vorlagen mit Nummern lassen sich so auch per
  API drucken. Alte Entwürfe werden übernommen

## 0.7.0
- **Neue Oberfläche** mit vier Bereichen: *Gestalten*, *Vorlagen*, *Verlauf* und *Drucker*. Am Handy liegen sie
  als Leiste unten, am PC oben
- **Vorschau auf einer Schneidematte** mit Lineal in echten Millimetern; Zoom über − / + (Mitte = automatisch)
- **Drucken immer sichtbar:** am PC rechts neben dem Inhalt, am Handy als feste Leiste unten. Der Knopf sagt,
  wie viele Etiketten herauskommen
- **Textformat als Leiste** (fett, kursiv, unterstrichen, durchgestrichen, invertiert, Ausrichtung);
  seltene Einstellungen stehen unter „Weitere Optionen“
- **Vorlagen:** eigene und fertige Vorlagen auf einer Seite, beide mit Vorschaubild. Der Name der geladenen
  Vorlage steht über dem Etikett
- **Mehrere Symbole in einem Druck:** Symbole wählst du jetzt aus einer Übersicht mit Suche. „Mehrere wählen“
  (oder „Jede Zeile eins“) macht aus jedem gewählten Symbol ein eigenes Etikett. Steht daneben eine Textliste,
  bekommt Zeile 1 das erste Symbol, Zeile 2 das zweite usw.; ein einzelnes Symbol steht auf allen Etiketten
- **Eigene Symbole hochladen:** ICO, PNG, JPG, SVG, GIF, BMP, WebP, TIFF und HEIC, auch mehrere auf einmal, direkt in
  der Symbolauswahl (Kachel „Hochladen“ oder hineinziehen). Farben werden automatisch in Schwarzweiß umgewandelt,
  leerer Rand wird abgeschnitten. Verwalten und löschen im Bereich *Drucker*
- Element *Bild* nimmt jetzt auch SVG und ICO
- **Verlauf** mit Vorschaubild je Druck; beim Laden kommen Listen vollständig zurück
- Meldungen erscheinen unten im Bild, Fehler bleiben bis zum Schließen stehen
- API, Vorlagen und gespeicherte Entwürfe bleiben unverändert gültig

## 0.6.5
- Seitenleisten-Eintrag „Etiketten“ auch für Benutzer ohne Admin-Rechte (`panel_admin: false`)

## 0.6.4
- „Platzhalter einfügen“ ist jetzt ein farbiger Knopf unter dem Textfeld und nicht mehr zu übersehen
- **`{cut}`**: an dieser Stelle schneiden. Der Text danach wird ein eigenes Etikett, alles in einem Druck
  (mit „Ein Streifen mit Schnittlinien“ nur eine gestrichelte Linie)
- **Datum mit Versatz:** `{date+30}` (in 30 Tagen), `{date+2w}`, `{date+6m:%m/%Y}`, `{date-1y}`; geht auch bei `{datetime}`
- Neue Platzhalter: `{weekday}` (Wochentag), `{month}` (Monat ausgeschrieben), `{year}`, `{kw}` (Kalenderwoche)

## 0.6.3
- **Drucken im Bereich Inhalt:** Anzahl, Schneiden, Spiegeln und der Druckknopf stehen jetzt unten in *Inhalt*,
  keine eigene Karte mehr
- **Platzhalter-Liste im Textblock:** aufklappbar unter dem Textfeld, jeder Platzhalter mit Beschreibung und
  Beispiel; Antippen fügt ihn an der Cursorposition ein. Auf/zu wird gemerkt

## 0.6.2
- Bereich *Etikett* lässt sich auf- und zuklappen wie *Verlauf* (Zustand wird gemerkt)
- Beispiel in der leeren Liste: „Etikett 1, Etikett 2 …“
- Leere Liste zeigt in der Vorschau nicht mehr „{wert}“

## 0.6.1
- **Serienetiketten im Bereich Inhalt:** das eigene Feld „Serienetiketten“ ist weg. Oben in *Inhalt*
  wählst du „Ein Etikett“, „Jede Zeile eins“ oder „Nummern“. Bei „Jede Zeile eins“ ist das erste
  Textfeld selbst die Liste, z. B. Räume untereinander tippen, jede Zeile wird ein Etikett
- Gespeicherte Entwürfe und Vorlagen mit alter Liste werden automatisch übernommen
- Platzhalter in Listenzeilen (z. B. „Gulasch {date}“) werden ersetzt
- Am Handy kein Hineinzoomen mehr beim Tippen in Felder

## 0.6.0
- **Vorlagen-Galerie** (Knopf im Bereich *Inhalt*): 12 fertige Vorlagen, z. B. Fächer-Streifen,
  Inventaraufkleber mit Barcode, Eigentum mit QR-Code, Tabellen mit schwarzem Kopf, Parkaufkleber,
  Gefrierschrank, Sicherungskasten. Die Vorschau zeigt sie auf dem eingelegten Band, Antippen übernimmt
  Etikett, Serie und Schnitt
- **Streifen mit Schnittlinien:** Schnitt „Ein Streifen mit Schnittlinien“ druckt alle Etiketten einer
  Serie am Stück, dazwischen eine gestrichelte Linie zum Abschneiden, und schneidet nur am Ende.
  Jedes Fach ist nur so lang wie sein Text (kein Mindestlänge-Vorschub je Etikett)
- **Block „Tabelle“:** bis zu 6 Zeilen übereinander, je Zeile Text, Barcode, QR-Code oder Symbol,
  Höhe, Ausrichtung, fett und weiß auf schwarz; Linien als Tabelle, nur zwischen den Zeilen oder keine
- **Block „Symbol“:** 82 Symbole (Drucker, Steckdose, Sicherung, Schneeflocke, Medikament …) aus
  Material Design Icons
- **HEIC-Bilder** (iPhone) auch am PC: kann der Browser ein Bild nicht lesen, wandelt das Add-on es um
- API: `cut: "strip"`, `GET /api/gallery`, `GET /api/icons`, `POST /api/image`

## 0.5.0
- **Serienetiketten** in einem eigenen Bereich, auch am Handy gut bedienbar:
  - *Liste*: eine Zeile pro Etikett eintippen oder CSV/TXT laden. Die Zeile landet bei `{wert}` im Inhalt,
    ohne Platzhalter ersetzt sie einfach den ersten Text. `|` trennt Zeilen auf einem Etikett.
    Mit „Erste Zeile = Spaltennamen“ werden Spalten (Tab, `;` oder `,`) zu Platzhaltern wie `{name}`
  - *Nummern*: erste Nummer, Anzahl, Schrittweite. Ohne `{n}` im Inhalt wird die Nummer an den ersten Text gehängt
- Vorschau: mit ‹ › durch alle Etiketten einer Serie blättern
- Steckdosen-Schalter aktualisiert sich sofort nach dem Schalten und erkennt Schalten in HA innerhalb von 5 s
- Bereich *Inhalt* steht jetzt vor *Etikett*
- API: `series` (Liste von Variablen je Etikett) und `page` (nur Vorschau); Werte von Platzhaltern dürfen
  Zeilenumbrüche enthalten

## 0.4.0
- **Bandanzeige:** Oben in der Kopfzeile zeigt ein Bandmuster das eingelegte Band in echter Farbe
  (Breite, Schrift- und Bandfarbe, z. B. „12 mm · Schwarz auf Weiß“), bei Fehlern gelb umrandet
- **Steckdose:** Ist `power_switch` eingerichtet, zeigt ein Schalter in der Kopfzeile den Zustand der
  Steckdose aus HA und schaltet sie ein/aus. Wird sie auch außerhalb (z. B. in HA) geschaltet, aktualisiert
  sich die Anzeige innerhalb von 20 s. Ist die Steckdose an, der Drucker aber aus, erscheint „Drucker starten“
- **Verlauf:** Einträge einzeln löschen (✕) oder den ganzen Verlauf leeren
- API: `GET /api/power`, `DELETE /api/history/<id>`, `DELETE /api/history`; `/api/status` liefert `power_state`
- Ausschalten von Hand stoppt den Leerlauf-Timer

## 0.3.3
- Doku: genaue Menünamen im Printer Setting Tool (Stromversorgungseinstellungen)

## 0.3.2
- Steckdosen-Automatik (`power_switch`) ist wieder der empfohlene Weg: Der PT-P700 lässt sich im
  Brother Printer Setting Tool so einstellen, dass er bei Netzanschluss automatisch startet
- Ist die Steckdose schon an, der Drucker aber per Auto-Aus aus, wird die Steckdose kurz aus- und
  wieder eingeschaltet (Zustand wird aus HA gelesen; sonst nach halber Wartezeit)
- Doku: Schritt-für-Schritt-Anleitung für Printer Setting Tool und Steckdose

## 0.3.1
- Doku: Der PT-P700 startet bei Strom-an nicht von selbst, die Steckdosen-Automatik (`power_switch`)
  hilft bei ihm daher nicht. Empfohlen ist jetzt, Auto-Aus im Drucker per Brother Printer Setting Tool
  abzuschalten (Schritt-für-Schritt-Anleitung)
- Fehlermeldung beim Einschalten über die Steckdose verweist auf diese Anleitung

## 0.3.0
- **Einschalt-Automatik:** Mit der Option `power_switch` (z. B. eine schaltbare Steckdose) schaltet das
  Add-on den Drucker vor dem Druck ein, wartet bis er am USB antwortet und schaltet ihn optional nach
  `power_off_idle` Minuten Leerlauf wieder aus
- Knopf *Einschalten* in der Oberfläche, `POST /api/power`
- Statusanzeige unterscheidet „Drucker aus“ von anderen Fehlern, Sensor meldet `aus`
- Experimentell: `keep_awake` fragt den Drucker regelmäßig ab, um Auto-Aus zu verhindern
- Doku: drei Wege gegen das automatische Abschalten

## 0.2.0
- **Eigener USB-Treiber** (Python/pyusb) statt ptouch-print: Brother-Rasterprotokoll direkt,
  Statusabfrage mit Bandbreite, Bandfarbe, Schriftfarbe und Fehlern (Abdeckung offen, kein Band …)
- **Etiketten-Editor** in der Seitenleiste mit Live-Vorschau in Bandfarbe, pixelgenau wie gedruckt
- Blöcke nebeneinander wie im P-touch Editor: Text, Barcode, QR-Code, Bild, Linie, Abstand
- Text: Schriftart, Größe in pt oder automatisch, fett, kursiv, unterstrichen, durchgestrichen,
  Zeilenausrichtung, Zeilenabstand, Drehung, invertiert
- Barcodes: Code 128, Code 39, EAN-13, EAN-8, UPC-A, ITF, ISBN-13, GS1-128
- Bilder mit Schwellwert, Kontrast oder Dithering
- Etikett: Bandbreite automatisch oder fest, feste Länge, Rand, Ausrichtung, Rahmen, invertiert
- Drucken: Anzahl, Nummerierung `{n}`, Kettendruck, Halbschnitt, ohne Schnitt, Spiegeln;
  mehrere Etiketten in einem Auftrag
- Platzhalter `{date}`, `{time}`, eigene Variablen über die API
- Vorlagen speichern/laden (`/data/templates`), Druckverlauf, eigene Schriften hochladen
- Optionaler Sensor `sensor.ptouch_band` (eingelegtes Band, Fehler)
- Trockenlauf-Option zum Testen ohne Drucker
- API bleibt kompatibel zu 0.1 (`{"text": …, "copies": …, "fontsize": …}`)

## 0.1.0
- Erstes Grundgerüst
- ptouch-print v1.9 wird beim Build aus dem Quellcode gebaut
- Web-UI über Ingress: Text (bis 4 Zeilen), Schrift, Größe, Anzahl, PNG-Vorschau, Drucker-/Bandinfo
- HTTP-API: `/api/status`, `/api/fonts`, `/api/preview`, `/api/print`
