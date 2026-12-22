#!/usr/bin/env python3
"""P-touch Etiketten – Web-Editor und HTTP-API für Brother P-touch (PT-P700 u. a.).

Der Drucker wird direkt per USB angesprochen (eigener Treiber in ptouch/), das
Etikett wird serverseitig gerendert. Vorschau und Druck nutzen denselben Code,
die Vorschau ist also pixelgenau.

Endpunkte (alle JSON):
  GET    /api/status                Drucker, Band (Breite, Farbe), Fehler
  GET    /api/meta                  Bandbreiten, Barcodetypen, Schnittmodi
  GET    /api/fonts                 Schriftfamilien
  GET    /api/icons                 Symbole für Block "icon" und Tabellenzeilen
  POST   /api/icons                 eigenes Symbol hochladen (multipart, Feld "file")
  DELETE /api/icons/<id>            eigenes Symbol löschen
  GET    /api/gallery?tape=12       fertige Vorlagen mit Vorschau
  POST   /api/image                 Bild (auch HEIC) -> PNG-data:-URL (multipart, Feld "file")
  POST   /api/fonts                 Schrift hochladen (multipart, Feld "file")
  POST   /api/preview               Vorschau rendern
  POST   /api/print                 Drucken
  GET    /api/templates             Vorlagen auflisten
  GET    /api/templates/<id>        Vorlage laden
  PUT    /api/templates/<id>        Vorlage speichern   {"name", "label"}
  DELETE /api/templates/<id>        Vorlage löschen
  GET    /api/history               letzte Druckaufträge
  DELETE /api/history/<id>          Eintrag aus dem Verlauf löschen
  DELETE /api/history               ganzen Verlauf löschen
  GET    /api/power                 Zustand der Steckdose (ohne USB-Abfrage)
  POST   /api/power                 Drucker über Steckdose ein-/ausschalten {"state": "on"|"off"}

Body für preview/print:
  {
    "label":     {...},              # Etikett (siehe ptouch/render.py), oder
    "template":  "gefrierschrank",   # gespeicherte Vorlage
    "text":      "Zeile 1\\nZeile 2", # Kurzform: einfacher Text
    "variables": {"inhalt": "Suppe"},# Platzhalter {inhalt} im Text
    "tape":      "auto" | 12,        # Bandbreite, auto = eingelegtes Band
    "copies":    1,
    "numbering": {"start": 1, "count": 5, "step": 1},   # {n} im Text
    "series":    [{"wert": "Mehl"}, {"wert": "Zucker"}], # ein Etikett pro Eintrag
    "page":      0,                  # nur Vorschau: welches Etikett der Serie
    "cut":       "full" | "half" | "chain" | "none",
    "mirror":    false
  }
"""

from __future__ import annotations

import base64
import ipaddress
import json
import logging
import os
import threading
import time
import urllib.request

from flask import Flask, jsonify, request, send_from_directory
from PIL import ImageFont

from ptouch import fonts
from ptouch import gallery
from ptouch import protocol as P
from ptouch import render as R
from ptouch.power import PowerManager, ha_service_caller, ha_state_getter
from ptouch.printer import DryRunPrinter, PrinterError, PrinterNotFound, UsbPrinter
from ptouch.storage import Storage, StorageError

PORT = int(os.environ.get("PORT", "8099"))
LOG_LEVEL = os.environ.get("LOG_LEVEL", "info").upper()
DEV_MODE = os.environ.get("DEV_MODE") == "1"
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() in ("1", "true", "yes")
DATA_DIR = os.environ.get("DATA_DIR", "/data")
SENSOR_INTERVAL = int(os.environ.get("SENSOR_INTERVAL", "0") or 0)
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN")
POWER_SWITCH = os.environ.get("POWER_SWITCH", "").strip()
POWER_ON_TIMEOUT = int(os.environ.get("POWER_ON_TIMEOUT", "30") or 30)
POWER_OFF_IDLE = int(os.environ.get("POWER_OFF_IDLE", "0") or 0)  # Minuten
KEEP_AWAKE = int(os.environ.get("KEEP_AWAKE", "0") or 0)          # Minuten
DEFAULT_TAPE = 12
MAX_PAGES = 100
STATUS_TTL = 20
# "strip": alle Etiketten als ein Streifen mit gestrichelten Schnittlinien, ein Schnitt am Ende
CUT_MODES = (*P.CUT_MODES, "strip")

ALLOWED_NET = ipaddress.ip_network("172.30.32.0/23")  # Ingress-Proxy + HA Core

logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ptouch")

app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
app.json.ensure_ascii = False

storage = Storage(DATA_DIR)
fonts.set_extra_dirs([storage.font_dir, "/share/ptouch/fonts"])
R.set_custom_icons(storage.icons())
printer = DryRunPrinter() if DRY_RUN else UsbPrinter()

_status_cache = {"time": 0.0, "data": None, "error": None}
_status_lock = threading.Lock()


class RequestError(ValueError):
    pass


# --------------------------------------------------------------------------- #
# Zugriff, Fehler
# --------------------------------------------------------------------------- #
@app.before_request
def only_internal():
    if DEV_MODE:
        return None
    try:
        addr = ipaddress.ip_address(request.remote_addr or "")
    except ValueError:
        return jsonify(ok=False, error="Zugriff verweigert"), 403
    if addr.is_loopback or addr in ALLOWED_NET:
        return None
    log.warning("Zugriff von %s abgelehnt", addr)
    return jsonify(ok=False, error="Zugriff verweigert"), 403


@app.errorhandler(R.LabelError)
@app.errorhandler(RequestError)
@app.errorhandler(StorageError)
def handle_bad_request(err):
    return jsonify(ok=False, error=str(err)), 400


@app.errorhandler(PrinterError)
def handle_printer(err):
    log.error("Drucker: %s", err)
    return jsonify(ok=False, error=str(err)), 503


@app.errorhandler(413)
def handle_too_large(_err):
    return jsonify(ok=False, error="Anfrage zu groß (max. 12 MB)"), 413


# --------------------------------------------------------------------------- #
# Hilfen
# --------------------------------------------------------------------------- #
def printer_status(max_age: float = STATUS_TTL) -> dict:
    """Status mit kurzem Cache, damit die Live-Vorschau nicht ständig USB abfragt."""
    with _status_lock:
        if time.monotonic() - _status_cache["time"] < max_age:
            if _status_cache["error"]:
                raise _status_cache["error"]
            return _status_cache["data"]
        try:
            data = printer.info()
            _status_cache.update(time=time.monotonic(), data=data, error=None)
            return data
        except PrinterError as err:
            _status_cache.update(time=time.monotonic(), data=None, error=err)
            raise
        except Exception as err:  # noqa: BLE001  (z. B. USB-Fehler)
            wrapped = PrinterError(f"USB-Fehler: {err}")
            _status_cache.update(time=time.monotonic(), data=None, error=wrapped)
            raise wrapped from err


power = PowerManager(POWER_SWITCH, ha_service_caller(SUPERVISOR_TOKEN),
                     probe=lambda: printer_status(0), on_timeout=POWER_ON_TIMEOUT,
                     idle_off_s=POWER_OFF_IDLE * 60, get_state=ha_state_getter(SUPERVISOR_TOKEN))


def resolve_tape(value, for_print: bool) -> tuple[int, bool]:
    """Bandbreite bestimmen. Gibt (mm, automatisch erkannt) zurück."""
    if value in (None, "", "auto", 0, "0"):
        try:
            st = printer_status(0 if for_print else STATUS_TTL)
            if st["tape_mm"] in P.TAPE_GEOMETRY:
                return st["tape_mm"], True
            if for_print:
                raise PrinterError("Kein passendes Band eingelegt")
        except PrinterError:
            if for_print:
                raise
        return DEFAULT_TAPE, False
    try:
        tape = int(value)
    except (TypeError, ValueError):
        raise RequestError("'tape' muss 'auto' oder eine Bandbreite in mm sein") from None
    if tape == 3:
        tape = 4
    if tape not in P.TAPE_GEOMETRY:
        raise RequestError(f"Bandbreite {tape} mm wird nicht unterstützt")
    return tape, False


def int_field(src: dict, name: str, default: int, lo: int, hi: int) -> int:
    try:
        v = int(src.get(name, default) if src.get(name) not in (None, "") else default)
    except (TypeError, ValueError):
        raise RequestError(f"'{name}' muss eine Zahl sein") from None
    if not lo <= v <= hi:
        raise RequestError(f"'{name}' muss zwischen {lo} und {hi} liegen")
    return v


def parse_request() -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise RequestError("JSON-Objekt erwartet")

    label = body.get("label")
    if label is None and body.get("template"):
        tpl = storage.get_template(str(body["template"]))
        label = tpl["label"]
    if label is None and "text" in body:
        # Kurzform (kompatibel zu v0.1): nur Text, "fontsize" in Pixeln
        block = {"type": "text", "text": str(body["text"]), "align": "center"}
        if body.get("font"):
            block["font"] = str(body["font"]).split(":")[0]
            block["bold"] = ":bold" in str(body["font"]).lower()
        try:
            px = int(body.get("fontsize") or 0)
        except (TypeError, ValueError):
            px = 0
        if px > 0:
            block["size"] = round(px / R.PT_TO_DOTS, 1)
        label = {"blocks": [block]}
    if not isinstance(label, dict):
        raise RequestError("'label', 'template' oder 'text' angeben")

    variables = body.get("variables") or {}
    if not isinstance(variables, dict):
        raise RequestError("'variables' muss ein Objekt sein")
    variables = {str(k): v for k, v in variables.items()}

    def as_int(name, default, lo, hi, src=body):
        return int_field(src, name, default, lo, hi)

    copies = as_int("copies", 1, 1, MAX_PAGES)
    numbering = body.get("numbering") or None
    if numbering is not None:
        if not isinstance(numbering, dict):
            raise RequestError("'numbering' muss ein Objekt sein")
        numbering = {"start": as_int("start", 1, -999999, 999999, numbering),
                     "count": as_int("count", 1, 1, MAX_PAGES, numbering),
                     "step": as_int("step", 1, -1000, 1000, numbering)}
    series = body.get("series") or None
    if series is not None:
        if not isinstance(series, list) or not all(isinstance(r, dict) for r in series):
            raise RequestError("'series' muss eine Liste von Objekten sein")
        if len(series) > MAX_PAGES:
            raise RequestError(f"Maximal {MAX_PAGES} Etiketten pro Serie")
        series = [{str(k): ("" if v is None else v) for k, v in r.items()} for r in series]
    page = as_int("page", 0, 0, MAX_PAGES * MAX_PAGES)
    cut = body.get("cut") or label.get("cut") or "full"
    if cut not in CUT_MODES:
        raise RequestError(f"'cut' muss einer von {', '.join(CUT_MODES)} sein")
    return {"label": label, "variables": variables, "copies": copies, "numbering": numbering,
            "series": series, "page": page,
            "cut": cut, "mirror": bool(body.get("mirror", label.get("mirror", False))),
            "tape": body.get("tape", label.get("tape", "auto")),
            "template": body.get("template")}


def number_settings(job: dict) -> dict | None:
    """Nummerierung aus dem Block "number" des Etiketts, wenn der Auftrag selbst keine vorgibt."""
    if "n" in job["variables"]:
        return None
    blocks = job["label"].get("blocks")
    for b in blocks if isinstance(blocks, list) else []:
        if isinstance(b, dict) and b.get("type") == "number":
            return {"start": int_field(b, "start", 1, -999999, 999999),
                    "count": int_field(b, "count", 1, 1, MAX_PAGES),
                    "step": int_field(b, "step", 1, -1000, 1000)}
    return None


def page_variables(job: dict) -> list[dict]:
    """Variablen je Etikett: Serie (eine Zeile je Etikett) oder Nummerierung, jeweils × Anzahl."""
    rows = [{}]
    n = job["numbering"] or number_settings(job)
    if job["series"]:
        first, step = (n["start"], n["step"]) if n else (1, 1)
        rows = [{"n": first + i * step, **r} for i, r in enumerate(job["series"])]
    elif n:
        rows = [{"n": n["start"] + i * n["step"]} for i in range(n["count"])]
    pages = []
    for row in rows:
        for _ in range(job["copies"]):
            pages.append({**job["variables"], **row})
    if len(pages) > MAX_PAGES:
        raise RequestError(f"Maximal {MAX_PAGES} Etiketten pro Auftrag")
    return pages


# --------------------------------------------------------------------------- #
# Routen
# --------------------------------------------------------------------------- #
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/status")
def status():
    force = request.args.get("refresh") == "1"
    extra = {"power_switch": power.entity, "power_state": power.state()}
    try:
        data = printer_status(0 if force else 3)
        return jsonify(ok=True, **data, **extra)
    except PrinterError as err:
        return jsonify(ok=False, error=str(err), off=isinstance(err, PrinterNotFound), **extra)


@app.get("/api/power")
def power_state():
    return jsonify(ok=True, entity=power.entity, state=power.state())


@app.post("/api/power")
def power_switch():
    body = request.get_json(silent=True) or {}
    if body.get("state") == "off":
        power.turn_off()
        with _status_lock:
            _status_cache["time"] = 0
        return jsonify(ok=True, state="off")
    data = power.turn_on()
    return jsonify(ok=True, state="on", **data)


@app.get("/api/meta")
def meta():
    return jsonify(
        tapes=[{"mm": mm, "label": "3,5 mm" if mm == 4 else f"{mm} mm", "dots": g[1]}
               for mm, g in sorted(P.TAPE_GEOMETRY.items())],
        barcodes=[{"id": k, "name": v} for k, v in R.BARCODES.items()],
        cut_modes=list(CUT_MODES), dpi=P.DPI, dry_run=DRY_RUN,
        min_length_mm=round(P.dots_to_mm(P.MIN_LENGTH_DOTS), 1),
    )


@app.post("/api/image")
def convert_image():
    """Bild (auch HEIC vom iPhone) in PNG umwandeln, wenn der Browser es nicht selbst kann."""
    f = request.files.get("file")
    if not f:
        raise RequestError("Keine Datei")
    img = R.open_image_bytes(f.read())
    return jsonify(ok=True, src=R.image_to_data_url(img))


@app.get("/api/icons")
def list_icons():
    own = [{"id": k, "label": v["label"], "own": True} for k, v in storage.icons().items()]
    return jsonify(icons=own + [{"id": k, "label": v["label"]} for k, v in
                                sorted(R.icons().items(), key=lambda kv: kv[1]["label"].lower())])


@app.post("/api/icons")
def upload_icon():
    """Eigenes Symbol (ICO, PNG, JPEG, GIF, BMP, WebP, TIFF …), wird schwarz-weiß gespeichert."""
    f = request.files.get("file")
    if not f:
        raise RequestError("Keine Datei")
    label = os.path.splitext(os.path.basename((f.filename or "").replace("\\", "/")))[0].replace("_", " ")
    icon_id = storage.add_icon(label, R.make_icon(R.open_image_bytes(f.read())))
    R.set_custom_icons(storage.icons())
    return jsonify(ok=True, id=icon_id, label=R.icon_label(icon_id))


@app.delete("/api/icons/<icon_id>")
def delete_icon(icon_id):
    storage.delete_icon(icon_id)
    R.set_custom_icons(storage.icons())
    return jsonify(ok=True)


@app.get("/api/icons/<name>.png")
def icon_png(name):
    import io  # noqa: PLC0415
    img = R.icon_image(name, 48)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), 200, {"Content-Type": "image/png", "Cache-Control": "max-age=86400"}


@app.get("/api/gallery")
def gallery_list():
    """Fertige Vorlagen mit Vorschau für die eingelegte (oder angegebene) Bandbreite."""
    try:
        tape, _ = resolve_tape(request.args.get("tape") or "auto", for_print=False)
    except RequestError:
        tape = DEFAULT_TAPE
    out = []
    for item in gallery.items():
        entry = {k: item.get(k) for k in ("id", "name", "description", "tape", "label", "series", "print")}
        try:
            rendered = R.render(item["label"], tape, gallery.sample_variables(item))
            entry["preview"] = "data:image/png;base64," + base64.b64encode(R.preview_png(rendered)).decode()
        except R.LabelError as err:
            entry["preview"], entry["error"] = None, str(err)
        out.append(entry)
    return jsonify(tape_mm=tape, items=out)


@app.get("/api/fonts")
def list_fonts():
    return jsonify(fonts=fonts.families(), default=fonts.DEFAULT_FAMILY)


@app.post("/api/fonts")
def upload_font():
    f = request.files.get("file")
    if not f or not f.filename:
        raise RequestError("Keine Datei")
    name = os.path.basename(f.filename)
    if not name.lower().endswith((".ttf", ".otf")):
        raise RequestError("Nur .ttf oder .otf")
    path = os.path.join(storage.font_dir, name)
    f.save(path)
    try:
        family, style = ImageFont.truetype(path, 10).getname()
    except OSError:
        os.remove(path)
        raise RequestError("Datei ist keine gültige Schrift") from None
    fonts.set_extra_dirs([storage.font_dir, "/share/ptouch/fonts"])
    return jsonify(ok=True, family=family, style=style)


def render_job(job: dict, tape: int, pages: list[dict]) -> list[R.Rendered]:
    out = [R.render(job["label"], tape, v) for v in pages]
    if job["cut"] == "strip":
        out = [R.join_strip(out)]
    return out


@app.post("/api/preview")
def preview():
    job = parse_request()
    tape, detected = resolve_tape(job["tape"], for_print=False)
    pages = page_variables(job)
    if job["cut"] == "strip":
        rendered, page = render_job(job, tape, pages)[0], 0
    else:
        page = min(job["page"], len(pages) - 1)
        rendered = R.render(job["label"], tape, pages[page])
    png = R.preview_png(rendered, job["mirror"])
    return jsonify(
        ok=True, image="data:image/png;base64," + base64.b64encode(png).decode(),
        width=rendered.image.width, height=rendered.image.height, tape_mm=tape,
        tape_detected=detected, margin_mm=rendered.margin_mm, length_mm=rendered.length_mm,
        warnings=rendered.warnings, count=len(pages), page=page, strip=job["cut"] == "strip",
    )


@app.post("/api/print")
def print_label():
    job = parse_request()
    if power.configured:
        power.ensure_on()
    tape, _ = resolve_tape(job["tape"], for_print=True)
    pages = page_variables(job)
    rendered = render_job(job, tape, pages)
    columns = [P.image_to_columns(r.image, tape) for r in rendered]
    data = P.build_job(columns, P.JobOptions(tape_mm=tape, cut="full" if job["cut"] == "strip" else job["cut"],
                                             margin_mm=rendered[0].margin_mm, mirror=job["mirror"]))
    log.debug("Auftrag: %d Etiketten, %d Bytes", len(pages), len(data))
    result = printer.print_job(data, len(rendered), expected_tape=tape,
                               length_mm=sum(r.length_mm for r in rendered))
    result["printed"] = len(pages)
    with _status_lock:
        _status_cache["time"] = 0
    power.touch()
    storage.add_history({
        "label": job["label"] if len(json.dumps(job["label"])) < 200_000 else None,
        "template": job["template"], "variables": job["variables"], "count": len(pages),
        "tape_mm": tape, "summary": summarize_series(job["series"]) or summarize(job["label"]),
        "series": job["series"],
    })
    log.info("Gedruckt: %d Etikett(en) auf %d mm%s", len(pages), tape,
             " als Streifen" if job["cut"] == "strip" else "")
    return jsonify(ok=True, warnings=rendered[-1].warnings, **result)


def summarize_series(series: list[dict] | None) -> str:
    """Kurzfassung einer Liste aus dem Editor: "Küche, Bad" bzw. die Namen der Symbole."""
    parts = []
    for row in series or []:
        icon = R.icon_label(str(row.get("symbol", "")))
        text = str(row.get("wert", "")).replace("\n", " / ")
        parts.append(" ".join(x for x in (f"[{icon}]" if icon else "", text) if x))
    return ", ".join(p for p in parts if p)[:200]


def summarize(label: dict) -> str:
    parts = []
    for b in label.get("blocks", []):
        if b.get("type") == "text":
            lines = b.get("lines") or str(b.get("text", "")).split("\n")
            parts.append(" / ".join(str(x) for x in lines if str(x).strip()))
        elif b.get("type") in ("barcode", "qr"):
            parts.append(f"[{b['type']}: {b.get('data', '')}]")
        elif b.get("type") == "number" and b.get("show", True):
            parts.append(f"{b.get('prefix') or ''}{b.get('start') or 0} …{b.get('suffix') or ''}")
        elif b.get("type") == "image":
            parts.append("[Bild]")
        elif b.get("type") == "icon":
            parts.append(f"[{R.icon_label(str(b.get('icon', ''))) or b.get('icon', '')}]")
        elif b.get("type") == "stack":
            parts.append(" / ".join(str(r.get("text", "")) for r in b.get("rows", []) if isinstance(r, dict)))
    return " · ".join(p for p in parts if p)[:200]


@app.get("/api/templates")
def templates():
    return jsonify(templates=storage.list_templates())


@app.get("/api/templates/<tpl_id>")
def get_template(tpl_id):
    return jsonify(ok=True, **storage.get_template(tpl_id))


@app.put("/api/templates/<tpl_id>")
def put_template(tpl_id):
    body = request.get_json(silent=True) or {}
    label = body.get("label")
    if not isinstance(label, dict):
        raise RequestError("'label' fehlt")
    R.render(label, DEFAULT_TAPE if label.get("tape") in (None, "auto") else int(label["tape"]))
    saved = storage.save_template(body.get("name") or tpl_id, label, body.get("variables"))
    return jsonify(ok=True, **saved)


@app.delete("/api/templates/<tpl_id>")
def delete_template(tpl_id):
    storage.delete_template(tpl_id)
    return jsonify(ok=True)


@app.get("/api/history")
def history():
    return jsonify(history=storage.history())


@app.delete("/api/history")
def clear_history():
    storage.delete_history()
    return jsonify(ok=True)


@app.delete("/api/history/<entry_id>")
def delete_history_entry(entry_id):
    storage.delete_history(entry_id)
    return jsonify(ok=True)


# --------------------------------------------------------------------------- #
# Sensor in Home Assistant (optional)
# --------------------------------------------------------------------------- #
def publish_sensor_loop():
    url = "http://supervisor/core/api/states/sensor.ptouch_band"
    while True:
        try:
            st = printer_status(SENSOR_INTERVAL / 2)
            state = st["tape_label"] if not st["errors"] else st["errors"][0]
            attrs = {"friendly_name": "P-touch Band", "icon": "mdi:label-outline",
                     "tape_mm": st["tape_mm"], "tape_color": st["tape_color"],
                     "text_color": st["text_color"], "media_type": st["media_type"],
                     "model": st.get("model"), "errors": st["errors"], "online": True}
        except Exception as err:  # noqa: BLE001
            state = "aus" if isinstance(err, PrinterNotFound) else "offline"
            attrs = {"friendly_name": "P-touch Band", "icon": "mdi:label-off-outline",
                     "online": False, "error": str(err)}
        try:
            req = urllib.request.Request(
                url, data=json.dumps({"state": state, "attributes": attrs}).encode(),
                headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}",
                         "Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=10).close()
        except Exception as err:  # noqa: BLE001
            log.debug("Sensor nicht aktualisiert: %s", err)
        time.sleep(SENSOR_INTERVAL)


def keep_awake_loop():
    """Experimentell: regelmäßige Statusabfrage, damit der Drucker nicht in Auto-Aus geht."""
    while True:
        time.sleep(KEEP_AWAKE * 60)
        try:
            printer_status(0)
            log.debug("Wachhalten: Drucker abgefragt")
        except PrinterError:
            pass


if __name__ == "__main__":
    from waitress import serve

    if SENSOR_INTERVAL > 0 and SUPERVISOR_TOKEN:
        threading.Thread(target=publish_sensor_loop, daemon=True).start()
        log.info("Sensor sensor.ptouch_band wird alle %d s aktualisiert", SENSOR_INTERVAL)
    if KEEP_AWAKE > 0:
        threading.Thread(target=keep_awake_loop, daemon=True).start()
        log.info("Wachhalten: Statusabfrage alle %d min", KEEP_AWAKE)
    if power.configured:
        log.info("Einschalt-Automatik über %s (Ausschalten nach %s)", power.entity,
                 f"{POWER_OFF_IDLE} min Leerlauf" if POWER_OFF_IDLE else "nie")
    log.info("Starte Web-UI auf Port %d%s", PORT, " (Trockenlauf)" if DRY_RUN else "")
    serve(app, host="0.0.0.0", port=PORT, threads=4)
