#!/usr/bin/env python3
"""P-touch Etiketten – Web-UI und HTTP-API rund um ptouch-print.

Endpunkte:
  GET  /             Web-UI (über Ingress in der HA-Seitenleiste)
  GET  /api/status   Ausgabe von `ptouch-print --info` (Drucker + Band)
  GET  /api/fonts    Verfügbare Schriftfamilien (fontconfig)
  POST /api/preview  PNG-Vorschau des Etiketts
  POST /api/print    Etikett drucken

JSON-Body für preview/print:
  {
    "text":     "Zeile 1\\nZeile 2",   # oder "lines": ["Zeile 1", "Zeile 2"]
    "fontsize": 32,                     # optional, leer/0/"auto" = automatisch
    "font":     "DejaVu Sans:bold",     # optional, fontconfig-Name
    "copies":   1                       # optional, 1–20 (nur print)
  }
"""

import ipaddress
import logging
import os
import subprocess
import tempfile
import threading

from flask import Flask, Response, jsonify, request, send_from_directory
from waitress import serve

PTOUCH = os.environ.get("PTOUCH_BIN", "/usr/local/bin/ptouch-print")
PORT = int(os.environ.get("PORT", "8099"))
LOG_LEVEL = os.environ.get("LOG_LEVEL", "info").upper()
DEV_MODE = os.environ.get("DEV_MODE") == "1"

MAX_LINES = 4
MAX_COPIES = 20
MAX_LINE_LEN = 200
TIMEOUT_S = 60

# Ingress-Proxy (172.30.32.2) und HA Core (172.30.32.1) liegen in diesem Netz.
ALLOWED_NET = ipaddress.ip_network("172.30.32.0/23")

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("ptouch")

app = Flask(__name__, static_folder="static")
usb_lock = threading.Lock()  # immer nur ein Zugriff auf den Drucker


class JobError(ValueError):
    """Ungültiger Druckauftrag (führt zu HTTP 400)."""


# --------------------------------------------------------------------------- #
# Hilfsfunktionen
# --------------------------------------------------------------------------- #
@app.before_request
def only_internal():
    """Nur Anfragen aus dem internen Supervisor-Netz zulassen."""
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


def run_ptouch(args):
    """ptouch-print mit Lock ausführen, gibt (returncode, ausgabe) zurück."""
    cmd = [PTOUCH, *args]
    log.debug("Aufruf: %s", cmd)
    with usb_lock:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S)
    output = "\n".join(s for s in (proc.stdout.strip(), proc.stderr.strip()) if s)
    log.debug("Exit %s: %s", proc.returncode, output)
    return proc.returncode, output


def parse_job(data):
    """JSON-Body prüfen und in ein Job-Dict umwandeln."""
    if not isinstance(data, dict):
        raise JobError("JSON-Objekt erwartet")

    lines = data.get("lines")
    if lines is None:
        lines = data.get("text", "")
    if isinstance(lines, str):
        lines = lines.replace("\r\n", "\n").split("\n")
    if not isinstance(lines, list):
        raise JobError("'lines' muss eine Liste oder 'text' ein String sein")

    lines = [str(line) for line in lines]
    while lines and not lines[-1].strip():
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        raise JobError("Kein Text angegeben")
    if len(lines) > MAX_LINES:
        raise JobError(f"Maximal {MAX_LINES} Zeilen möglich")
    if any(len(line) > MAX_LINE_LEN for line in lines):
        raise JobError(f"Maximal {MAX_LINE_LEN} Zeichen pro Zeile")

    fontsize = data.get("fontsize")
    if fontsize in (None, "", 0, "0", "auto"):
        fontsize = None
    else:
        try:
            fontsize = int(fontsize)
        except (TypeError, ValueError):
            raise JobError("'fontsize' muss eine Zahl sein") from None
        if not 4 <= fontsize <= 200:
            raise JobError("'fontsize' muss zwischen 4 und 200 liegen")

    font = str(data.get("font") or "").strip() or None

    try:
        copies = int(data.get("copies") or 1)
    except (TypeError, ValueError):
        raise JobError("'copies' muss eine Zahl sein") from None
    if not 1 <= copies <= MAX_COPIES:
        raise JobError(f"'copies' muss zwischen 1 und {MAX_COPIES} liegen")

    return {"lines": lines, "fontsize": fontsize, "font": font, "copies": copies}


def build_args(job, png_path=None):
    """Argumente für ptouch-print (Syntax ab v1.7: --text … --newline …).

    Die Form --option=wert verhindert, dass Text mit führendem '-' als
    Option interpretiert wird.
    """
    args = []
    if job["font"]:
        args.append(f"--font={job['font']}")
    if job["fontsize"]:
        args.append(f"--fontsize={job['fontsize']}")
    if png_path:
        args.append(f"--writepng={png_path}")

    lines = [line if line.strip() else " " for line in job["lines"]]
    args.append(f"--text={lines[0]}")
    args.extend(f"--newline={line}" for line in lines[1:])
    return args


def get_job():
    return parse_job(request.get_json(silent=True))


# --------------------------------------------------------------------------- #
# Fehlerbehandlung
# --------------------------------------------------------------------------- #
@app.errorhandler(JobError)
def handle_job_error(err):
    return jsonify(ok=False, error=str(err)), 400


@app.errorhandler(subprocess.TimeoutExpired)
def handle_timeout(_err):
    log.error("ptouch-print hat nicht rechtzeitig geantwortet")
    return jsonify(ok=False, error="Zeitüberschreitung beim Drucker"), 504


@app.errorhandler(FileNotFoundError)
def handle_missing_binary(_err):
    log.error("ptouch-print nicht gefunden: %s", PTOUCH)
    return jsonify(ok=False, error="ptouch-print ist nicht installiert"), 500


# --------------------------------------------------------------------------- #
# Routen
# --------------------------------------------------------------------------- #
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/status")
def status():
    code, output = run_ptouch(["--info"])
    return jsonify(ok=code == 0, output=output)


@app.get("/api/fonts")
def fonts():
    try:
        proc = subprocess.run(
            ["fc-list", ":", "family"], capture_output=True, text=True, timeout=10
        )
        families = sorted(
            {line.split(",")[0].strip() for line in proc.stdout.splitlines() if line.strip()}
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        families = []
    return jsonify(fonts=families)


@app.post("/api/preview")
def preview():
    job = get_job()
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "preview.png")
        code, output = run_ptouch(build_args(job, png))
        if code != 0 or not os.path.exists(png):
            return jsonify(ok=False, error=output or "Keine Vorschau erzeugt"), 502
        with open(png, "rb") as fh:
            data = fh.read()
    return Response(data, mimetype="image/png", headers={"Cache-Control": "no-store"})


@app.post("/api/print")
def print_label():
    job = get_job()
    output = ""
    for i in range(job["copies"]):
        code, output = run_ptouch(build_args(job))
        if code != 0:
            log.error("Druck fehlgeschlagen (%d/%d): %s", i + 1, job["copies"], output)
            return jsonify(ok=False, printed=i, error=output or "Druck fehlgeschlagen"), 502
    log.info("Gedruckt (%dx): %s", job["copies"], " | ".join(job["lines"]))
    return jsonify(ok=True, printed=job["copies"], output=output)


if __name__ == "__main__":
    log.info("Starte Web-UI auf Port %d", PORT)
    serve(app, host="0.0.0.0", port=PORT, threads=4)
