# P-touch HA App

Home-Assistant-Add-on, mit dem ein per USB angeschlossener **Brother P-touch PT-P700**
direkt am Raspberry Pi mit Home Assistant OS druckt: über einen Etiketten-Editor in der
Seitenleiste und über eine HTTP-API für Skripte und Automationen.

Ziel ist der Funktionsumfang des P-touch Editors, nur eben aus Home Assistant heraus.
Was schon geht und was noch kommt: [docs/ROADMAP.md](docs/ROADMAP.md).

## Aufbau

```
├── repository.yaml          # macht das Repo zu einem HA-Add-on-Repository
├── ptouch_label/            # das Add-on
│   ├── config.yaml
│   ├── Dockerfile           # Alpine + Python, kein Kompilieren nötig
│   ├── run.sh
│   ├── DOCS.md / CHANGELOG.md
│   ├── app/
│   │   ├── server.py        # Web-UI + API (Flask/waitress)
│   │   ├── ptouch/
│   │   │   ├── protocol.py  # Brother-Rasterprotokoll (Status, Raster, Schnitt …)
│   │   │   ├── printer.py   # USB (pyusb) + Trockenlauf
│   │   │   ├── render.py    # Etikett -> 1-Bit-Bild (Text, Barcode, QR, Bild …)
│   │   │   ├── fonts.py     # Schriften finden
│   │   │   └── storage.py   # Vorlagen, Verlauf unter /data
│   │   └── static/          # Editor (HTML/CSS/JS, ohne Build-Schritt)
│   └── tests/               # pytest, laufen ohne Drucker
└── docs/
    ├── ROADMAP.md
    ├── PROJEKT-HINWEISE.md  # Kontext für das Claude-Projekt
    └── ha-config/           # rest_command + Skripte zum Einfügen
```

## Installation

**Über GitHub (empfohlen):**
1. Einstellungen → Add-ons → Add-on Store → ⋮ → *Repositories* →
   `https://github.com/83nn1/P-touch-HA-App` hinzufügen.
2. „P-touch Etiketten“ installieren und starten (der erste Build dauert auf dem Pi ein paar Minuten).
3. Updates: Version in `ptouch_label/config.yaml` erhöhen, pushen, in HA aktualisieren.

**Lokal (zum Entwickeln):** Ordner `ptouch_label` in die Samba-Freigabe `addons` kopieren →
Add-on Store → ⋮ → *Nach Updates suchen* → unter *Lokale Add-ons* installieren.

## Drucker vorbereiten
Editor-Lite-Modus ausschalten (Editor-Lite-Taste halten, bis die grüne LED erlischt).
Danach meldet sich der PT-P700 als Drucker statt als USB-Laufwerk.

## Home Assistant anbinden
Siehe `docs/ha-config/`:
- `rest_command.yaml` → neue Datei, in `configuration.yaml` mit `rest_command: !include rest_command.yaml` einbinden
- `scripts.yaml` → Skripte `etikett_drucken`, `etikett_datum` und `etikett_vorlage` anhängen

## Lokal testen (ohne HA, ohne Drucker)
```bash
cd ptouch_label
pip install flask waitress pillow pyusb -r requirements.txt pytest
python -m pytest tests                      # Tests
cd app && DEV_MODE=1 DRY_RUN=1 DATA_DIR=/tmp/ptouch python3 server.py
# -> http://localhost:8099
```
`DRY_RUN=1` simuliert einen Drucker mit 12-mm-Band und legt die Druckdaten unter
`/tmp/ptouch-dryrun/` ab.

## Lizenz und Danksagung
Das Rasterprotokoll folgt Brothers „Raster Command Reference“; die Modelltabellen sind mit
[ptouch-print](https://dominic.familie-radermacher.ch/projekte/ptouch-print/) (GPL-3.0) und
[brother_pt](https://github.com/treideme/brother_pt) (Apache-2.0) abgeglichen. Es wird kein
Code dieser Projekte mitgeliefert.
