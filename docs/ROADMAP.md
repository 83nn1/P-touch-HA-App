# Roadmap: Funktionsumfang wie P-touch Editor

Stand: v0.6.0. ✅ = umgesetzt, 🔜 = als Nächstes sinnvoll, 💡 = später/Idee.

## Drucker und Band
- ✅ Direkter USB-Treiber (Brother-Rasterprotokoll), kein CUPS, kein ptouch-print
- ✅ Bandbreite, Bandart, Band- und Schriftfarbe automatisch erkennen
- ✅ Fehlermeldungen (kein Band, Abdeckung offen, falsches Band, Überhitzung …)
- ✅ Schnitt nach jedem Etikett, Kettendruck, Halbschnitt*, ohne Schnitt, Spiegeln
- ✅ Mehrere Etiketten in einem Auftrag (spart Vorlauf)
- ✅ Sensor `sensor.ptouch_band` in Home Assistant
- ✅ Einschalten vor dem Druck über schaltbare Steckdose (PT-P700: im Printer Setting Tool „automatisch einschalten“ aktivieren), Ausschalten nach Leerlauf
- ✅ Test auf echter Hardware (PT-P700)
- ✅ Streifen: mehrere Etiketten am Stück mit gestrichelten Schnittlinien, ein Schnitt am Ende
- 💡 Schrumpfschlauch (HSe) mit eigener Druckfläche, 360-dpi-Modelle (PT-P900)

\* Der PT-P700 hat laut Datenblatt nur Vollschnitt; Halbschnitt ist für Modelle wie den PT-E550W gedacht.

## Layout
- ✅ Blöcke nebeneinander (Text, Barcode, QR-Code, Bild, Linie, Abstand), umsortieren, duplizieren
- ✅ Automatische oder feste Länge, Rand, Ausrichtung, Abstand zwischen Blöcken
- ✅ Rahmen (eckig/rund), invertiertes Etikett oder invertierte Blöcke
- 🔜 Freies Layout: Objekte frei auf dem Etikett platzieren (Drag & Drop, wie Editor-Modus „Express/Profi“)
- ✅ Blöcke übereinander / Tabellen (Block „Tabelle“: Zeilen mit Text, Barcode, QR oder Symbol, Linien, invertierte Zeilen)
- ✅ Vorlagen-Galerie mit fertigen Inventar-, Fach- und Vorratsetiketten
- 🔜 Mehrere Spalten in einer Tabellenzeile (z. B. „Drucker | Vertrieb“)
- 🔜 Feste Blockbreite, Rahmen pro Block
- 💡 Rahmen-Designs und Hintergrundmuster aus dem Editor

## Text
- ✅ Schriftart, Größe in pt oder automatisch, fett, kursiv, unterstrichen, durchgestrichen
- ✅ Mehrere Zeilen, Zeilenausrichtung, Zeilenabstand, Drehung 90/180/270°
- ✅ Eigene Schriften (Upload oder /share/ptouch/fonts)
- 🔜 Unterschiedliche Größen/Stile je Zeile
- 🔜 Senkrechter Text (Buchstaben untereinander), Zeichenabstand, Breite stauchen
- 💡 Kontur-/Schattenschrift

## Codes und Grafik
- ✅ Code 128, Code 39, EAN-13/8, UPC-A, ITF, ISBN-13, GS1-128, QR-Code
- ✅ Bilder mit Schwellwert, Kontrast, Dithering
- 🔜 DataMatrix, PDF417
- ✅ Symbol-Bibliothek (Auswahl aus Material Design Icons)
- ✅ HEIC-Bilder (iPhone)
- 💡 Clipart-Sammlung wie im Editor

## Daten und Automatisierung
- ✅ Platzhalter `{date}`, `{time}`, `{n}` und eigene Variablen
- ✅ Nummerierung (Start, Anzahl, Schrittweite)
- ✅ Vorlagen speichern/laden, per API mit Variablen drucken
- ✅ Druckverlauf mit „Laden“
- ✅ Seriendruck aus Liste oder CSV
- 🔜 Platzhalter aus HA-Entitäten (`{state:sensor.xyz}`) direkt im Etikett
- 🔜 HA-Aktion `ptouch.print` über eine kleine Integration statt rest_command
- 💡 Vorlagen-Import aus P-touch-Editor-Dateien (.lbx sind ZIP+XML, grundsätzlich lesbar)
