# ptouch-ha

Home-Assistant-Add-on, mit dem ein per USB angeschlossener **Brother P-touch PT-P700**
direkt am Raspberry Pi mit Home Assistant OS druckt: über eine Web-UI in der
Seitenleiste und über eine HTTP-API für Skripte und Automationen.

Unter der Haube: [ptouch-print](https://dominic.familie-radermacher.ch/projekte/ptouch-print/)
von Dominic Radermacher (libusb, kein CUPS nötig).

## Aufbau

```
ptouch-ha/
├── repository.yaml          # macht das Repo zu einem HA-Add-on-Repository
├── ptouch_label/            # das Add-on
│   ├── config.yaml
│   ├── Dockerfile           # baut ptouch-print + Laufzeit (Python/Flask)
│   ├── run.sh
│   ├── DOCS.md / CHANGELOG.md
│   └── app/
│       ├── server.py        # Web-UI + API
│       └── static/index.html
└── docs/
    ├── PROJEKT-HINWEISE.md  # Kontext für das Claude-Projekt
    └── ha-config/           # rest_command + Skripte zum Einfügen
```

## Installation

**Variante A – lokal (zum Entwickeln):**
1. Ordner `ptouch_label` in die Samba-Freigabe `addons` kopieren → `/addons/ptouch_label`.
2. Einstellungen → Add-ons → Add-on Store → ⋮ → *Nach Updates suchen*.
3. Unter *Lokale Add-ons* „P-touch Etiketten“ installieren (der erste Build dauert auf dem Pi ein paar Minuten).

**Variante B – über GitHub:**
1. In `repository.yaml` und `ptouch_label/config.yaml` die GitHub-URL eintragen und pushen.
2. Add-on Store → ⋮ → *Repositories* → Repo-URL hinzufügen.
3. Updates: Version in `config.yaml` erhöhen, pushen, in HA aktualisieren.

## Drucker vorbereiten
Editor-Lite-Modus ausschalten (Editor-Lite-Taste halten, bis die grüne LED erlischt).
Danach meldet sich der PT-P700 als Drucker statt als USB-Laufwerk.

## Home Assistant anbinden
Siehe `docs/ha-config/`:
- `rest_command.yaml` → neue Datei, in `configuration.yaml` mit `rest_command: !include rest_command.yaml` einbinden
- `scripts.yaml` → Skripte `etikett_drucken` und `etikett_datum` anhängen

## Lokal testen (ohne HA)
```bash
cd ptouch_label/app
pip install flask waitress
DEV_MODE=1 PTOUCH_BIN=/usr/bin/ptouch-print python3 server.py
# -> http://localhost:8099
```

## Lizenz
ptouch-print steht unter GPL-3.0. Dieses Repo baut es nur beim Image-Build aus dem Original-Repo.
