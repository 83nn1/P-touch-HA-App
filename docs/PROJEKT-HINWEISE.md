# Projekt: P-touch Etiketten-Add-on für Home Assistant

## Ziel
Mein Brother P-touch PT-P700 (nur USB) hängt am Raspberry Pi mit Home Assistant OS.
Ein eigenes HA-Add-on stellt eine Web-UI (Ingress, Seitenleiste) und eine HTTP-API bereit,
damit ich Etiketten aus dem Browser und aus Skripten/Automationen drucken kann.

## Setup
- Hardware: Raspberry Pi (aarch64) mit HA OS, Drucker per USB
- Drucker: eigener Python-Treiber (pyusb) für das Brother-Rasterprotokoll in `ptouch_label/app/ptouch/` (seit v0.2, vorher ptouch-print)
- Rendering: Pillow, python-barcode, qrcode; Vorschau und Druck nutzen denselben Renderer
- Web: Python Flask + waitress auf Port 8099, Ingress aktiv, kein Port nach außen
- Repo: GitHub `83nn1/P-touch-HA-App`, aufgebaut als Add-on-Repository (repository.yaml + Ordner ptouch_label/)
- HA-Config liegt per Samba als Laufwerk Z: am PC; rest_command in eigener rest_command.yaml, Skripte in scripts.yaml

## Regeln für die Zusammenarbeit
- Immer vollständige, direkt einfügbare Dateien liefern, jeweils mit Pfad im Repo
- Bei jeder Änderung am Add-on: Version in config.yaml erhöhen und CHANGELOG.md ergänzen
- HA-YAML getrennt nach Zieldatei liefern
- Auf meine HA-Instanz nur lesend zugreifen; Schreibaktionen nur, wenn ich sie ausdrücklich freigebe
- Sprich mich mit "du" an

## Bekannte Eigenheiten
- PT-P700 muss aus dem Editor-Lite-Modus sein (Taste halten, bis die grüne LED erlischt)
- PT-P700 schickt nach `ESC i a 01` (Rastermodus) eine Statusantwort, die gelesen werden muss
- Vor jedem geschnittenen Etikett ca. 25 mm Vorlauf (Hardware); Kettendruck spart Band
- P700 geht nach Leerlauf in Auto-Aus und verschwindet vom USB; Einschalten nur per Taste oder Strom
  Lösung (2026-11-29): Im Brother Printer Setting Tool automatisches Einschalten bei Netzanschluss
  aktivieren, dann schaltet das Add-on über eine Steckdose (Option power_switch) ein. Ab Werk startet er
  bei Strom-an NICHT selbst
- Supervisor ab 2026.04: kein BUILD_FROM mehr, Basis-Image direkt per FROM im Dockerfile
- Add-on-Hostname für rest_command: lokal `local-ptouch-label`, aus dem GitHub-Repo laut Info-Seite

## Stand
- v0.1.0: Grundgerüst mit ptouch-print
- v0.2.0: eigener Treiber, Editor mit Blöcken (Text, Barcode, QR, Bild, Linie, Abstand), Vorlagen,
  Nummerierung, Platzhalter, Verlauf, Sensor. Nur ohne Drucker getestet (Trockenlauf + Tests).
- v0.3.0: Einschalt-Automatik über Steckdose (power_switch), Wachhalten (experimentell)
- v0.3.1: (überholt) Steckdose als wirkungslos dokumentiert
- v0.3.2: Steckdose + „automatisch einschalten“ im Printer Setting Tool ist der empfohlene Weg; Steckdose
  wird aus/an geschaltet, wenn sie schon an ist und der Drucker per Auto-Aus aus ist
- v0.7.0: neue Oberfläche (Gestalten, Vorlagen, Verlauf, Drucker). Farben und Abstände als CSS-Variablen oben in
  app.css, Symbole als SVG-Sprite in index.html, Blockfelder steuern ihre Lage über wide/bar/more in app.js
- Nächste Schritte: siehe docs/ROADMAP.md
