"""Fertige Vorlagen (Galerie), angelehnt an typische P-touch-Editor-Vorlagen.

Jede Vorlage ist ein normales Etikett (siehe render.py) mit "tape": "auto", passt sich also
der eingelegten Bandbreite an. "tape" nennt die empfohlene Breite, "series" und "print"
sind Voreinstellungen für den Editor. Bei "series.mode": "list" steht die Beispielliste in
"series.text"; der Editor schreibt sie in den ersten Text-Block (dort steht dafür "{wert}").
"""

from __future__ import annotations

import copy


def _stack(rows, border="grid", **kw):
    return {"type": "stack", "border": border, "line_width": 2, "rows": rows, **kw}


def _row(text, **kw):
    return {"kind": "text", "text": text, **kw}


FACH_BEISPIEL = "Desinfektionsmittel\nSalben\nInsekten / Allergie\nGrippe\nMagen\nAugen\nKopfweh\nVitamine"

GALLERY = [
    {
        "id": "faecher",
        "name": "Fächer-Streifen",
        "description": "Ein Fach pro Zeile, alles als ein Streifen mit Schnittlinien",
        "tape": 12,
        "label": {"tape": "auto", "margin": 1.5, "blocks": [{"type": "text", "text": "{wert}"}]},
        "series": {"mode": "list", "text": FACH_BEISPIEL, "header": False},
        "print": {"cut": "strip"},
    },
    {
        "id": "inventar",
        "name": "Inventaraufkleber",
        "description": "Eigentum von, Firma invertiert, Barcode mit laufender Nummer",
        "tape": 24,
        "label": {"tape": "auto", "frame": "round", "frame_width": 3, "margin": 2, "blocks": [_stack([
            _row("Eigentum von", weight=0.8, align="left"),
            _row("Musterfirma GmbH", bold=True, invert=True),
            {"kind": "barcode", "text": "INV-{n:05d}", "weight": 2.2},
        ], border="none")]},
        "series": {"mode": "numbers"},
    },
    {
        "id": "eigentum",
        "name": "Eigentum von",
        "description": "Kopf invertiert, darunter Barcode mit Nummer",
        "tape": 18,
        "label": {"tape": "auto", "frame": "round", "frame_width": 2, "blocks": [_stack([
            _row("Eigentum von", invert=True, bold=True),
            _row("Musterfirma GmbH", invert=True, bold=True),
            {"kind": "barcode", "text": "{n:07d}", "weight": 2},
        ], border="none")]},
        "series": {"mode": "numbers"},
    },
    {
        "id": "eigentum_qr",
        "name": "Eigentum mit QR-Code",
        "description": "Firma, Abteilung und Nummer links, QR-Code rechts",
        "tape": 18,
        "label": {"tape": "auto", "gap": 3, "blocks": [
            _stack([_row("Musterfirma GmbH", bold=True, align="left"),
                    _row("Vertriebsabteilung", align="left"),
                    _row("{n:07d}", bold=True, align="left", weight=1.6)], border="none"),
            {"type": "qr", "data": "{n:07d}", "ecc": "M", "size": 100, "border": 0},
        ]},
        "series": {"mode": "numbers"},
    },
    {
        "id": "inventar_schwarz",
        "name": "Inventaraufkleber schwarz",
        "description": "Weiß auf Schwarz, große Inventarnummer",
        "tape": 24,
        "label": {"tape": "auto", "invert": True, "margin": 2, "blocks": [_stack([
            _row("EIGENTUM VON", weight=0.7),
            _row("Musterfirma GmbH", weight=0.7),
            _row("AB-{n:04d}", bold=True, weight=1.6),
            _row("Tel. 0123 456789", weight=0.6),
        ], border="none")]},
        "series": {"mode": "numbers"},
    },
    {
        "id": "geraet_datum",
        "name": "Gerät mit Datum",
        "description": "Tabelle mit Gerät und Datum, daneben Barcode",
        "tape": 18,
        "label": {"tape": "auto", "gap": 4, "blocks": [
            _stack([_row("Drucker", bold=True), _row("{date}")]),
            {"type": "barcode", "symbology": "code128", "data": "000000-{n:03d}", "module": 2,
             "height": 100, "show_text": True, "quiet": False},
        ]},
        "series": {"mode": "numbers"},
    },
    {
        "id": "inventar_symbol",
        "name": "Inventar mit Symbol",
        "description": "Symbol und Gerät links, Abteilung, Datum und Nummer rechts",
        "tape": 24,
        "label": {"tape": "auto", "gap": 0, "blocks": [
            _stack([_row("Drucker", bold=True), {"kind": "icon", "text": "printer", "weight": 2}]),
            _stack([_row("Vertriebsabteilung"), _row("{date}"), _row("K335-{n:04d}")]),
        ]},
        "series": {"mode": "numbers"},
    },
    {
        "id": "drei_zeilen",
        "name": "Tabelle, 3 Zeilen",
        "description": "Drei umrandete Zeilen, erste fett",
        "tape": 18,
        "label": {"tape": "auto", "blocks": [_stack([
            _row("Drucker", bold=True), _row("{date}"), _row("Vertriebsabteilung")])]},
    },
    {
        "id": "kopf_invertiert",
        "name": "Tabelle mit schwarzem Kopf",
        "description": "Kopfzeile weiß auf schwarz, darunter Felder",
        "tape": 18,
        "label": {"tape": "auto", "blocks": [_stack([
            _row("Drucker", bold=True, invert=True), _row("{date}"), _row("Vertriebsabteilung")],
            line_width=3)]},
    },
    {
        "id": "parken",
        "name": "Parkaufkleber",
        "description": "Titel weiß auf schwarz, Nummer im weißen Feld",
        "tape": 18,
        "label": {"tape": "auto", "invert": True, "blocks": [_stack([
            _row("PARKERLAUBNIS", bold=True),
            _row("{n:08d}", bold=True, invert=True, weight=1.2),
        ], border="none")]},
        "series": {"mode": "numbers"},
    },
    {
        "id": "gefroren",
        "name": "Gefrierschrank",
        "description": "Schneeflocke, Inhalt und Einfrierdatum; jede Zeile ein Etikett",
        "tape": 12,
        "label": {"tape": "auto", "gap": 2, "blocks": [
            {"type": "icon", "icon": "snowflake", "scale": 90},
            {"type": "text", "text": "{wert}", "bold": True, "align": "left"},
            {"type": "text", "text": "eingefroren\n{date}", "align": "left", "size": 0},
        ]},
        "series": {"mode": "list", "text": "Gulasch\nGemüsesuppe\nBolognese", "header": False},
    },
    {
        "id": "sicherung",
        "name": "Sicherungskasten",
        "description": "Blitz-Symbol, eine Sicherung pro Zeile, als Streifen",
        "tape": 9,
        "label": {"tape": "auto", "gap": 1.5, "margin": 1, "blocks": [
            {"type": "icon", "icon": "flash", "scale": 90},
            {"type": "text", "text": "{wert}", "bold": True},
        ]},
        "series": {"mode": "list", "text": "F1 Küche\nF2 Bad\nF3 Wohnzimmer\nF4 Schlafzimmer", "header": False},
        "print": {"cut": "strip"},
    },
]


def sample_variables(item: dict) -> dict:
    series = item.get("series") or {}
    first = (series.get("text") or "Beispiel").split("\n")[0]
    return {"n": 1, "wert": first}


def items() -> list[dict]:
    return copy.deepcopy(GALLERY)
