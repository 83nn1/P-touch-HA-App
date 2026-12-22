"""Tests ohne Drucker: Protokoll, Rendering und API (Trockenlauf).

Ausführen:  cd ptouch_label && python -m pytest tests
"""

import base64
import datetime as dt
import io
import os
import sys

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from ptouch import protocol as P  # noqa: E402
from ptouch import render as R  # noqa: E402


# --------------------------------------------------------------------------- #
# Protokoll
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("data", [
    b"", b"\x00" * 16, b"\xff" * 16, bytes(range(16)), b"\x00\x00\x01\x01\x01\x02" * 3,
    bytes([7]) * 200, bytes(range(256)),
])
def test_packbits_roundtrip(data):
    assert P.unpackbits(P.packbits(data)) == data


def test_packbits_compresses_runs():
    assert P.packbits(b"\x00" * 16) == b"\xf1\x00"


def test_status_parse():
    st = P.Status.parse(P.fake_status(24, tape_color=0x06, err2=0x10))
    d = st.to_dict()
    assert d["tape_mm"] == 24 and d["printable_dots"] == 128
    assert d["tape_color"] == "Gelb"
    assert d["errors"] == ["Abdeckung offen"]


def test_status_rejects_garbage():
    with pytest.raises(ValueError):
        P.Status.parse(b"\x00" * 32)


def test_columns_are_centered_and_msb_first():
    # 12-mm-Band: 70 druckbare Pins, 29 frei auf jeder Seite
    img = Image.new("1", (2, 70), 1)
    img.putpixel((0, 0), 0)    # oberster druckbarer Pin
    img.putpixel((1, 69), 0)   # unterster druckbarer Pin
    cols = P.image_to_columns(img, 12)
    assert int.from_bytes(cols[0], "big") == 1 << (127 - 29)
    assert int.from_bytes(cols[1], "big") == 1 << 29


def test_full_tape_uses_all_pins():
    img = Image.new("1", (1, 128), 0)
    assert P.image_to_columns(img, 24)[0] == b"\xff" * 16


def test_build_and_decode_job():
    img = Image.new("1", (50, 70), 1)
    ImageDraw.Draw(img).rectangle([10, 10, 40, 60], fill=0)
    cols = P.image_to_columns(img, 12)
    job = P.build_job([cols, cols, cols], P.JobOptions(tape_mm=12, cut="chain", margin_mm=2))
    assert job.startswith(P.INVALIDATE + P.INITIALIZE + P.RASTER_MODE)
    assert job.endswith(P.PRINT_AND_FEED)
    decoded = P.decode_job(job)
    assert len(decoded["pages"]) == 3
    assert [p["info"]["page"] for p in decoded["pages"]] == [0, 1, 1]
    assert all(p["columns"] == cols for p in decoded["pages"])
    assert decoded["pages"][0]["info"] == {"tape_mm": 12, "lines": 50, "page": 0}
    assert ("advanced", 0x00) in decoded["commands"]   # Kettendruck: Bit 3 aus
    assert ("mode", 0x40) in decoded["commands"]       # Auto-Schnitt
    assert ("margin", 14) in decoded["commands"]


def test_cut_modes():
    cols = [bytes(16)]
    full = P.decode_job(P.build_job([cols], P.JobOptions(12, cut="full")))["commands"]
    half = P.decode_job(P.build_job([cols], P.JobOptions(12, cut="half")))["commands"]
    none = P.decode_job(P.build_job([cols], P.JobOptions(12, cut="none")))["commands"]
    assert ("advanced", 0x08) in full
    assert ("advanced", 0x0C) in half
    assert ("mode", 0x00) in none


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
NOW = dt.datetime(2026, 11, 28, 9, 5)


def _ink(img):
    return img.convert("L").histogram()[0]


def test_substitute():
    assert R.substitute("{date} {time}", now=NOW) == "28.11.2026 09:05"
    assert R.substitute("{date:%Y-%m-%d}", now=NOW) == "2026-11-28"
    assert R.substitute("Nr {n:03d}", {"n": 7}) == "Nr 007"
    assert R.substitute("{inhalt} {unbekannt}", {"inhalt": "Suppe"}) == "Suppe {unbekannt}"


@pytest.mark.parametrize("tape", P.TAPE_WIDTHS)
def test_text_fits_every_tape(tape):
    r = R.render({"blocks": [{"type": "text", "text": "Hallo\nWelt"}]}, tape)
    assert r.image.height == P.printable_dots(tape)
    assert r.image.mode == "1"
    assert _ink(r.image) > 0
    assert not r.warnings


def test_auto_size_grows_with_tape():
    small = R.render({"blocks": [{"type": "text", "text": "ABC"}]}, 6).image.width
    big = R.render({"blocks": [{"type": "text", "text": "ABC"}]}, 24).image.width
    assert big > small * 2


def test_fixed_length_and_alignment():
    r = R.render({"length": 60, "margin": 2, "blocks": [{"type": "text", "text": "X"}]}, 12)
    assert abs(r.length_mm - 60) < 0.5


def test_too_long_content_warns():
    r = R.render({"length": 10, "blocks": [{"type": "text", "text": "Sehr langer Text"}]}, 12)
    assert r.warnings


def test_barcode_and_qr():
    r = R.render({"blocks": [{"type": "barcode", "symbology": "ean13", "data": "400638133393"},
                             {"type": "qr", "data": "https://example.org"}]}, 24)
    assert _ink(r.image) > 500


def test_invalid_barcode():
    with pytest.raises(R.LabelError):
        R.render({"blocks": [{"type": "barcode", "symbology": "ean13", "data": "abc"}]}, 12)


def test_qr_too_big_for_tape():
    with pytest.raises(R.LabelError):
        R.render({"blocks": [{"type": "qr", "data": "x" * 300}]}, 6)


def test_image_block():
    src = Image.new("RGBA", (300, 150), (255, 255, 255, 0))
    ImageDraw.Draw(src).ellipse([0, 0, 299, 149], fill=(0, 0, 0, 255))
    buf = io.BytesIO()
    src.save(buf, "PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    r = R.render({"blocks": [{"type": "image", "src": url}]}, 12)
    assert r.image.width == pytest.approx(140, abs=3)  # 2:1 auf 70 Punkte Höhe
    dith = R.render({"blocks": [{"type": "image", "src": url, "dither": True}]}, 12)
    assert _ink(dith.image) > 0


def test_frame_and_invert():
    plain = R.render({"blocks": [{"type": "text", "text": "A"}]}, 12).image
    framed = R.render({"frame": "box", "blocks": [{"type": "text", "text": "A"}]}, 12).image
    inv = R.render({"invert": True, "blocks": [{"type": "text", "text": "A"}]}, 12).image
    assert framed.getpixel((0, 0)) == 0 and plain.getpixel((0, 0)) != 0
    assert _ink(inv) > inv.width * inv.height / 2


def test_rotated_text_fits():
    r = R.render({"blocks": [{"type": "text", "text": "Nr. 12", "rotate": 90}]}, 12)
    assert r.image.height == 70 and _ink(r.image) > 0


def test_validation_errors():
    for bad in ({"blocks": [{"type": "nope"}]}, {"blocks": "x"}, {"frame": "zigzag"},
                {"blocks": [{"type": "text", "text": "a", "size": "groß"}]}):
        with pytest.raises(R.LabelError):
            R.render(bad, 12)


# --------------------------------------------------------------------------- #
# API im Trockenlauf
# --------------------------------------------------------------------------- #
@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEV_MODE", "1")
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    sys.modules.pop("server", None)
    import server  # noqa: PLC0415
    server.printer.out_dir = str(tmp_path / "jobs")
    return server.app.test_client(), server


def test_api_preview_and_print(client):
    c, server = client
    label = {"blocks": [{"type": "text", "text": "Nr. {n}"}]}
    r = c.post("/api/preview", json={"label": label, "numbering": {"start": 5, "count": 3}})
    assert r.status_code == 200 and r.json["count"] == 3 and r.json["tape_mm"] == 12
    r = c.post("/api/print", json={"label": label, "numbering": {"start": 5, "count": 3}, "cut": "chain"})
    assert r.status_code == 200 and r.json["printed"] == 3
    decoded = P.decode_job(server.printer.last_job)
    assert len(decoded["pages"]) == 3
    assert c.get("/api/history").json["history"][0]["count"] == 3


def test_api_legacy_text(client):
    c, _ = client
    r = c.post("/api/print", json={"text": "Hallo\nWelt", "copies": 2, "fontsize": 24})
    assert r.status_code == 200 and r.json["printed"] == 2


def test_api_wrong_tape(client):
    c, _ = client
    r = c.post("/api/print", json={"text": "x", "tape": 24})
    assert r.status_code == 503 and "12 mm" in r.json["error"]


def test_api_templates(client):
    c, server = client
    label = {"blocks": [{"type": "text", "text": "Eingefroren {date}\n{inhalt}"}]}
    r = c.put("/api/templates/Gefrierschrank", json={"name": "Gefrierschrank", "label": label})
    assert r.status_code == 200 and r.json["id"] == "gefrierschrank"
    assert c.get("/api/templates").json["templates"][0]["name"] == "Gefrierschrank"
    r = c.post("/api/print", json={"template": "gefrierschrank", "variables": {"inhalt": "Suppe"}})
    assert r.status_code == 200
    assert c.delete("/api/templates/gefrierschrank").status_code == 200
    assert c.post("/api/print", json={"template": "gefrierschrank"}).status_code == 400


def test_api_bad_request(client):
    c, _ = client
    assert c.post("/api/preview", json={"label": {"blocks": [{"type": "x"}]}}).status_code == 400
    assert c.post("/api/preview", data="nope").status_code == 400


# --------------------------------------------------------------------------- #
# Einschalt-Automatik
# --------------------------------------------------------------------------- #
def test_power_manager_turns_on_and_waits():
    from ptouch.power import PowerManager  # noqa: PLC0415
    from ptouch.printer import PrinterNotFound  # noqa: PLC0415

    calls, state = [], {"on": False, "probes": 0}

    def call(action, entity):
        calls.append((action, entity))
        state["on"] = action == "turn_on"

    def probe():
        state["probes"] += 1
        if not state["on"] or state["probes"] < 4:  # USB braucht ein paar Versuche
            raise PrinterNotFound("aus")
        return {"tape_mm": 12}

    pm = PowerManager("switch.ptouch", call, probe, on_timeout=2, poll_s=0.01)
    assert pm.ensure_on() == {"tape_mm": 12}
    assert calls == [("turn_on", "switch.ptouch")]


def test_power_manager_without_switch_or_timeout():
    from ptouch.power import PowerManager  # noqa: PLC0415
    from ptouch.printer import PrinterNotFound  # noqa: PLC0415

    def probe():
        raise PrinterNotFound("aus")

    with pytest.raises(PrinterNotFound):
        PowerManager(None, lambda *a: None, probe).ensure_on()
    with pytest.raises(PrinterNotFound, match="meldet sich"):
        PowerManager("switch.x", lambda *a: None, probe, on_timeout=0.05, poll_s=0.01).ensure_on()


def test_api_print_powers_on(client, monkeypatch):
    c, server = client
    from ptouch.power import PowerManager  # noqa: PLC0415

    server.printer.powered = False
    with server._status_lock:
        server._status_cache["time"] = 0
    calls = []

    def call(action, entity):
        calls.append(action)
        server.printer.powered = action == "turn_on"

    monkeypatch.setattr(server, "power", PowerManager(
        "switch.ptouch", call, lambda: server.printer_status(0), on_timeout=2, poll_s=0.01))
    st = c.get("/api/status?refresh=1").json
    assert st["ok"] is False and st["off"] is True and st["power_switch"] == "switch.ptouch"
    r = c.post("/api/print", json={"text": "Hallo"})
    assert r.status_code == 200 and calls == ["turn_on"]
    assert c.post("/api/power", json={"state": "off"}).json["state"] == "off"
    assert calls == ["turn_on", "turn_off"]


def test_power_manager_cycles_when_plug_already_on():
    from ptouch.power import PowerManager  # noqa: PLC0415
    from ptouch.printer import PrinterNotFound  # noqa: PLC0415

    calls, state = [], {"plug": "on", "printer": False}

    def call(action, entity):
        calls.append(action)
        state["plug"] = "on" if action == "turn_on" else "off"
        # Drucker startet nur, wenn Strom neu angelegt wird
        state["printer"] = action == "turn_on" and calls[-2:] == ["turn_off", "turn_on"]

    def probe():
        if not state["printer"]:
            raise PrinterNotFound("aus")
        return {"ok": True}

    pm = PowerManager("switch.p", call, probe, on_timeout=1, poll_s=0.01, cycle_off_s=0,
                      get_state=lambda e: state["plug"])
    assert pm.ensure_on() == {"ok": True}
    assert calls == ["turn_off", "turn_on"]

    # Zustand unbekannt: erst einschalten, nach halber Wartezeit einmal aus/an
    calls.clear(); state.update(plug="on", printer=False)
    pm = PowerManager("switch.p", call, probe, on_timeout=0.2, poll_s=0.01, cycle_off_s=0)
    assert pm.ensure_on() == {"ok": True}
    assert calls == ["turn_on", "turn_off", "turn_on"]


def test_api_history_delete(client):
    c, server = client
    for t in ("A", "B", "C"):
        assert c.post("/api/print", json={"text": t}).status_code == 200
    items = c.get("/api/history").json["history"]
    assert len(items) == 3 and all(h.get("id") for h in items)
    assert c.delete(f"/api/history/{items[1]['id']}").status_code == 200
    rest = c.get("/api/history").json["history"]
    assert [h["id"] for h in rest] == [items[0]["id"], items[2]["id"]]
    assert c.delete("/api/history/gibtsnicht").status_code == 400
    assert c.delete("/api/history").status_code == 200
    assert c.get("/api/history").json["history"] == []


def test_history_migrates_old_entries(tmp_path):
    import json as _json  # noqa: PLC0415
    from ptouch.storage import Storage  # noqa: PLC0415
    st = Storage(str(tmp_path))
    with open(st.history_file, "w", encoding="utf-8") as fh:
        _json.dump([{"time": 1, "count": 1}, {"time": 2, "count": 2}], fh)
    items = st.history()
    assert all(h["id"] for h in items) and len({h["id"] for h in items}) == 2
    st.add_history({"count": 3})
    assert len(st.history()) == 3


def test_api_power_state(client):
    c, server = client
    assert c.get("/api/power").json == {"ok": True, "entity": None, "state": None}
    states = {"light.plug": "on"}
    server.power.entity = "light.plug"
    server.power.get_state = states.get
    assert c.get("/api/power").json["state"] == "on"
    st = c.get("/api/status").json
    assert st["power_switch"] == "light.plug" and st["power_state"] == "on"


def test_api_series(client):
    c, server = client
    label = {"blocks": [{"type": "text", "text": "{wert}"}]}
    rows = [{"wert": "Mehl"}, {"wert": "Zucker\nfein"}, {"wert": "Salz"}]
    r = c.post("/api/preview", json={"label": label, "series": rows, "page": 1})
    assert r.status_code == 200 and r.json["count"] == 3 and r.json["page"] == 1
    r = c.post("/api/preview", json={"label": label, "series": rows, "page": 99})
    assert r.json["page"] == 2
    r = c.post("/api/print", json={"label": label, "series": rows, "copies": 2})
    assert r.status_code == 200 and r.json["printed"] == 6
    assert c.post("/api/preview", json={"label": label, "series": "x"}).status_code == 400
    assert c.post("/api/preview", json={"label": label, "series": [{}] * 101}).status_code == 400


def test_series_value_with_line_break_renders_two_lines():
    label = {"blocks": [{"type": "text", "text": "{wert}"}]}
    one = R.render(label, 12, {"wert": "Zucker"})
    two = R.render(label, 12, {"wert": "Zucker\nfein"})
    # zwei Zeilen → kleinere Schrift, aber beide passen aufs Band
    assert two.image.height <= P.printable_dots(12)
    assert not two.warnings and one.image.width != two.image.width


def test_stack_block_rows_and_kinds():
    label = {"blocks": [{"type": "stack", "border": "grid", "rows": [
        {"text": "Drucker", "bold": True, "invert": True},
        {"kind": "barcode", "text": "K-{n:03d}", "weight": 2},
        {"kind": "icon", "text": "printer"},
        {"kind": "qr", "text": "x"}]}]}
    r = R.render(label, 24, {"n": 7})
    assert r.image.height == P.printable_dots(24) and r.image.width > 20
    with pytest.raises(R.LabelError):
        R.render({"blocks": [{"type": "stack", "rows": [{"text": "x"}] * 7}]}, 24)
    with pytest.raises(R.LabelError):
        R.render({"blocks": [{"type": "stack", "rows": [{"text": "x"}] * 6}]}, 4)


def test_icon_block():
    r = R.render({"blocks": [{"type": "icon", "icon": "snowflake"}]}, 12)
    assert r.image.width > 10
    with pytest.raises(R.LabelError):
        R.render({"blocks": [{"type": "icon", "icon": "gibtsnicht"}]}, 12)


def test_strip_joins_pages(client):
    c, server = client
    label = {"blocks": [{"type": "text", "text": "{wert}"}]}
    rows = [{"wert": "Salben"}, {"wert": "Grippe"}, {"wert": "Magen"}]
    single = c.post("/api/preview", json={"label": label, "series": rows[:1]}).json
    r = c.post("/api/preview", json={"label": label, "series": rows, "cut": "strip"}).json
    assert r["strip"] and r["count"] == 3 and r["width"] > 2 * single["width"]
    r = c.post("/api/print", json={"label": label, "series": rows, "cut": "strip"})
    assert r.status_code == 200 and r.json["printed"] == 3
    assert len(P.decode_job(server.printer.last_job)["pages"]) == 1


def test_gallery_and_icons(client):
    c, _ = client
    items = c.get("/api/gallery?tape=24").json["items"]
    assert len(items) >= 10 and all(i["preview"] for i in items)
    icons = c.get("/api/icons").json["icons"]
    assert any(i["id"] == "printer" for i in icons)
    assert c.get("/api/icons/printer.png").status_code == 200


def test_image_upload_heic(client, tmp_path):
    pytest.importorskip("pillow_heif")
    c, _ = client
    path = tmp_path / "x.heic"
    Image.new("RGB", (40, 20), "black").save(path)
    with open(path, "rb") as fh:
        r = c.post("/api/image", data={"file": (fh, "x.heic")}, content_type="multipart/form-data")
    assert r.status_code == 200 and r.json["src"].startswith("data:image/png;base64,")


def test_substitute_nested_value():
    now = dt.datetime(2026, 11, 29, 8, 0)
    out = R.substitute("{wert}", {"wert": "Gulasch {date}"}, now)
    assert out.startswith("Gulasch ") and "{date}" not in out
    # kein Endlos-Selbstbezug
    assert R.substitute("{wert}", {"wert": "{wert}"}, now) == "{wert}"


def test_substitute_extra():
    now = dt.datetime(2026, 1, 31, 8, 0)  # Samstag
    assert R.substitute("{date+30}", now=now) == "02.03.2026"
    assert R.substitute("{date+1m}", now=now) == "28.02.2026"
    assert R.substitute("{date+6m:%m/%Y}", now=now) == "07/2026"
    assert R.substitute("{date-1y}", now=now) == "31.01.2025"
    assert R.substitute("{date+2w}", now=now) == "14.02.2026"
    assert R.substitute("{weekday}, {month} {year}", now=now) == "Samstag, Jänner 2026"
    assert R.substitute("KW {kw}", now=now) == "KW 5"
    assert R.substitute("A{cut}B", now=now) == "AB"
    assert R.substitute("{inhalt+1}", {"inhalt": "x"}, now) == "{inhalt+1}"


def test_symbol_series_and_history(client):
    """Mehrere Symbole in einem Druck: ein Etikett je Symbol, Verlauf merkt sich die Liste."""
    c, _ = client
    label = {"blocks": [{"type": "text", "text": ""}, {"type": "icon", "icon": "{symbol}"}]}
    rows = [{"symbol": "printer"}, {"symbol": "snowflake"}, {"symbol": ""}]
    images = [c.post("/api/preview", json={"label": label, "series": rows, "page": i}).json for i in range(3)]
    assert images[0]["count"] == 3
    assert images[0]["image"] != images[1]["image"]
    alone = c.post("/api/preview", json={"label": {"blocks": [{"type": "icon", "icon": "printer"}]}}).json
    assert images[0]["image"] == alone["image"]  # leerer Text daneben kostet keinen Platz
    assert c.post("/api/print", json={"label": label, "series": rows[:2]}).json["printed"] == 2
    entry = c.get("/api/history").json["history"][0]
    assert entry["series"] == rows[:2]
    assert entry["summary"] == "[Drucker], [Gefroren]"


@pytest.mark.parametrize("fmt", ["ICO", "PNG", "JPEG", "GIF", "BMP", "WEBP", "TIFF"])
def test_custom_icon_formats(client, fmt):
    c, _ = client
    img = Image.new("RGB", (64, 64), "white")
    ImageDraw.Draw(img).rectangle([16, 16, 47, 47], fill="#d33")
    buf = io.BytesIO()
    img.save(buf, fmt)
    r = c.post("/api/icons", data={"file": (io.BytesIO(buf.getvalue()), f"Mein_Logo.{fmt.lower()}")})
    assert r.status_code == 200 and r.json["label"] == "Mein Logo"
    icon = r.json["id"]
    assert c.get("/api/icons").json["icons"][0] == {"id": icon, "label": "Mein Logo", "own": True}
    assert c.get(f"/api/icons/{icon}.png").status_code == 200
    out = R.icon_image(icon, 40)
    assert abs(out.width - 40) <= 2 and out.getpixel((out.width // 2, 20)) == 0  # zugeschnitten, gefüllt
    label = {"blocks": [{"type": "icon", "icon": "{symbol}"}]}
    r = c.post("/api/print", json={"label": label, "series": [{"symbol": icon}, {"symbol": "printer"}]})
    assert r.json["printed"] == 2
    assert c.delete(f"/api/icons/{icon}").status_code == 200
    assert c.post("/api/preview", json={"label": {"blocks": [{"type": "icon", "icon": icon}]}}).status_code == 400


def test_custom_icon_white_on_transparent_and_errors(client):
    c, _ = client
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse([4, 4, 27, 27], fill=(255, 255, 255, 255))
    out = R.make_icon(img)
    assert out.getpixel((out.width // 2, out.height // 2)) == 0
    pale = Image.new("RGB", (32, 32), "white")
    ImageDraw.Draw(pale).rectangle([8, 8, 23, 23], fill="#ffe066")
    assert R.make_icon(pale).size == (16, 16)
    with pytest.raises(R.LabelError):
        R.make_icon(Image.new("RGB", (8, 8), "white"))
    assert c.post("/api/icons", data={"file": (io.BytesIO(b"kein bild"), "x.ico")}).status_code == 400
    assert c.delete("/api/icons/index").status_code == 400
    assert c.delete("/api/icons/printer").status_code == 400


def test_number_block(client):
    """Block "number" bringt seine Nummerierung selbst mit (auch in Vorlagen per API)."""
    c, _ = client
    num = {"type": "number", "prefix": "Regal ", "start": 8, "count": 3, "step": 2, "digits": 3}
    r = c.post("/api/preview", json={"label": {"blocks": [num]}, "page": 1}).json
    text = c.post("/api/preview", json={"label": {"blocks": [{"type": "text", "text": "Regal 010"}]}}).json
    assert r["count"] == 3 and r["image"] == text["image"]
    # show=false: nur Werte für {n} in anderen Blöcken; bei einer Liste zählt die Liste
    label = {"blocks": [{"type": "text", "text": "{wert} {n}"}, {**num, "show": False}]}
    r = c.post("/api/preview", json={"label": label, "series": [{"wert": "A"}, {"wert": "B"}], "page": 1}).json
    text = c.post("/api/preview", json={"label": {"blocks": [{"type": "text", "text": "B 10"}]}}).json
    assert r["count"] == 2 and r["image"] == text["image"]
    # ausdrückliche Nummerierung im Auftrag geht vor
    r = c.post("/api/preview", json={"label": {"blocks": [num]}, "numbering": {"start": 1, "count": 7}}).json
    assert r["count"] == 7
    assert c.put("/api/templates/regal", json={"name": "Regal", "label": {"blocks": [num]}}).status_code == 200
    assert c.post("/api/print", json={"template": "regal"}).json["printed"] == 3
    bad = {"blocks": [{**num, "count": 101}]}
    assert c.post("/api/preview", json={"label": bad}).status_code == 400
