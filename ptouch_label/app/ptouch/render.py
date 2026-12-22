"""Etiketten-Layout -> 1-Bit-Bild in Druckkopf-Auflösung (180 dpi).

Ein Etikett besteht aus Blöcken, die nebeneinander auf dem Band liegen
(wie die Blöcke im P-touch Editor):

  text     mehrzeiliger Text, Schrift/Größe/Fett/Kursiv/Unterstrichen, Ausrichtung, Drehung
  barcode  Code 128, Code 39, EAN-13, EAN-8, UPC-A, ITF, ISBN-13 …
  qr       QR-Code
  image    Bild (PNG/JPG/GIF/BMP als data:-URL), Schwellwert oder Dithering
  spacer   fester Abstand
  line     senkrechte Trennlinie
  number   laufende Nummer: prefix, start, count, step, digits, suffix; Textoptionen wie bei text.
           show=false druckt nichts, legt aber die Werte für {n} in anderen Blöcken fest
  icon     Symbol (Material Design Icons, Teilmenge in ptouch/icons/)
  stack    Zeilen übereinander (Tabelle): Text, Barcode, QR-Code oder Symbol je Zeile,
           mit Linien und invertierten Zeilen, z. B. für Inventaraufkleber

Bildkonvention intern: Modus "L", 0 = Tinte (schwarz), 255 = frei.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import io
import json
import os
import re
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageOps

try:  # HEIC/HEIF (iPhone-Fotos), optional
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIF = True
except Exception:  # noqa: BLE001
    HEIF = False

from . import fonts
from . import protocol as P

BLACK, WHITE = 0, 255
MAX_BLOCKS = 30
MAX_LINES = 8
MAX_TEXT = 500
MAX_LENGTH_MM = 1000
PT_TO_DOTS = P.DPI / 72  # 1 pt = 2,5 Druckpunkte

BARCODES = {
    "code128": "Code 128",
    "code39": "Code 39",
    "ean13": "EAN-13",
    "ean8": "EAN-8",
    "upca": "UPC-A",
    "itf": "ITF (2 aus 5 verschränkt)",
    "isbn13": "ISBN-13",
    "gs1_128": "GS1-128",
}
QR_ECC = {"L": 1, "M": 0, "Q": 3, "H": 2}  # Werte von qrcode.constants


class LabelError(ValueError):
    """Ungültige Etikettendefinition (HTTP 400)."""


@dataclass
class Rendered:
    image: Image.Image          # Modus "1", Höhe = druckbare Pins
    tape_mm: int
    margin_mm: float
    warnings: list[str] = field(default_factory=list)

    @property
    def length_mm(self) -> float:
        return round(P.dots_to_mm(self.image.width) + 2 * self.margin_mm, 1)


# --------------------------------------------------------------------------- #
# Platzhalter
# --------------------------------------------------------------------------- #
_PLACEHOLDER = re.compile(r"\{(\w+)([+-]\d+[a-zA-Z]?)?(?::([^{}]*))?\}")

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]


def _shift(now: dt.datetime, offset: str | None) -> dt.datetime:
    """'+30' / '+30d' Tage, '+2w' Wochen, '+6m' Monate, '+1y'/'+1j' Jahre (auch negativ)."""
    if not offset:
        return now
    unit = offset[-1].lower() if offset[-1].isalpha() else "d"
    n = int(offset.rstrip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"))
    if unit in ("d", "t"):
        return now + dt.timedelta(days=n)
    if unit == "w":
        return now + dt.timedelta(weeks=n)
    if unit in ("m", "y", "j"):
        months = n * (12 if unit in ("y", "j") else 1)
        y, m = divmod(now.month - 1 + months, 12)
        year, month = now.year + y, m + 1
        nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
        last = (nxt - dt.timedelta(days=1)).day
        return now.replace(year=year, month=month, day=min(now.day, last))
    return now


def substitute(text: str, variables: dict | None = None, now: dt.datetime | None = None) -> str:
    """{date}, {date+30}, {date+6m:%m/%Y}, {time}, {datetime}, {weekday}, {month}, {kw}, {year},
    {n}, {n:03d} und eigene Variablen. Ein Versatz (+/-N mit d/w/m/y) geht bei allen Datumsangaben."""
    variables = variables or {}
    now = now or dt.datetime.now()

    def repl(m):
        name, offset, fmt = m.group(1), m.group(2), m.group(3)
        low = name.lower()
        when = _shift(now, offset)
        if low in ("date", "datum"):
            return when.strftime(fmt or "%d.%m.%Y")
        if low in ("time", "zeit"):
            return when.strftime(fmt or "%H:%M")
        if low == "datetime":
            return when.strftime(fmt or "%d.%m.%Y %H:%M")
        if low in ("weekday", "wochentag"):
            return WOCHENTAGE[when.weekday()]
        if low in ("month", "monat"):
            return MONATE[when.month - 1]
        if low == "kw":
            return format(when.isocalendar()[1], fmt) if fmt else str(when.isocalendar()[1])
        if low in ("year", "jahr"):
            return str(when.year)
        if low == "cut":
            return ""  # Trennstelle wird im Editor in eigene Etiketten aufgeteilt
        if offset:
            return m.group(0)
        if name in variables:
            value = variables[name]
            if isinstance(value, str) and "{" in value:
                # Platzhalter im Wert (z. B. Listenzeile "Gulasch {date}"), eine Ebene tief
                value = substitute(value, {k: v for k, v in variables.items() if k != name}, now)
            if fmt:
                try:
                    return format(value, fmt)
                except (ValueError, TypeError):
                    return str(value)
            return str(value)
        return m.group(0)

    return _PLACEHOLDER.sub(repl, text)


# --------------------------------------------------------------------------- #
# Hilfen
# --------------------------------------------------------------------------- #
def _num(value, default, lo, hi, name, cast=float):
    if value in (None, ""):
        return default
    try:
        value = cast(value)
    except (TypeError, ValueError):
        raise LabelError(f"'{name}' muss eine Zahl sein") from None
    if not lo <= value <= hi:
        raise LabelError(f"'{name}' muss zwischen {lo} und {hi} liegen")
    return value


def _choice(value, options, default, name):
    if value in (None, ""):
        return default
    if value not in options:
        raise LabelError(f"'{name}' muss einer von {', '.join(map(str, options))} sein")
    return value


def _blank(w: int, h: int) -> Image.Image:
    return Image.new("L", (max(1, w), max(1, h)), WHITE)


def _invert_block(img: Image.Image, pad: int) -> Image.Image:
    out = Image.new("L", (img.width + 2 * pad, img.height), BLACK)
    out.paste(ImageOps.invert(img), (pad, 0))
    return out


# --------------------------------------------------------------------------- #
# Text
# --------------------------------------------------------------------------- #
def _line_box(font):
    """Gemeinsame Ober-/Unterkante für alle Zeilen, damit Zeilen gleichmäßig stehen."""
    top = font.getbbox("ÄÖÜHdbflk|", anchor="ls")[1]
    bottom = font.getbbox("gjpqyÇ|", anchor="ls")[3]
    return top, bottom  # top < 0 (über Grundlinie), bottom > 0


def _render_text(lines, path, size, fake_bold, fake_italic, underline, strike, align, spacing):
    font = fonts.load(path, size)
    top, bottom = _line_box(font)
    line_h = bottom - top
    pitch = max(1, round(line_h * spacing))
    stroke = max(1, round(size / 22)) if fake_bold else 0
    shear = 0.21 if fake_italic else 0.0

    rendered = []
    for text in lines:
        if not text:
            rendered.append(None)
            continue
        bbox = font.getbbox(text, anchor="ls", stroke_width=stroke)
        x0 = min(0, bbox[0])
        width = max(int(font.getlength(text)), bbox[2]) - x0 + 2 * stroke
        img = _blank(width, line_h + 2 * stroke)
        draw = ImageDraw.Draw(img)
        draw.text((-x0 + stroke, -top + stroke), text, font=font, fill=BLACK, anchor="ls",
                  stroke_width=stroke, stroke_fill=BLACK)
        thick = max(1, round(size / 14))
        if underline:
            y = -top + stroke + max(1, round(bottom * 0.35))
            draw.rectangle([0, y, img.width - 1, min(img.height - 1, y + thick - 1)], fill=BLACK)
        if strike:
            y = -top + stroke - round((-top) * 0.33)
            draw.rectangle([0, y, img.width - 1, y + thick - 1], fill=BLACK)
        if shear:
            extra = int(img.height * shear) + 1
            img = img.transform((img.width + extra, img.height), Image.Transform.AFFINE,
                                (1, shear, -extra + 0, 0, 1, 0), resample=Image.Resampling.BILINEAR,
                                fillcolor=WHITE)
        rendered.append(img)

    n = len(lines)
    block_w = max([im.width for im in rendered if im is not None] or [1])
    block_h = line_h + 2 * stroke + pitch * (n - 1)
    out = _blank(block_w, block_h)
    for i, img in enumerate(rendered):
        if img is None:
            continue
        if align == "center":
            x = (block_w - img.width) // 2
        elif align == "right":
            x = block_w - img.width
        else:
            x = 0
        out.paste(img, (x, i * pitch), mask=ImageOps.invert(img))
    return out


def text_block(b: dict, avail: int, ctx: dict, warnings: list) -> Image.Image:
    raw = b.get("lines")
    if raw is None:
        raw = str(b.get("text", "")).replace("\r\n", "\n").split("\n")
    if not isinstance(raw, list):
        raise LabelError("Text: 'lines' muss eine Liste sein")
    # Platzhalter dürfen Zeilenumbrüche enthalten (z. B. Serienetiketten "Mehl|Type 700")
    lines = [y for x in raw for y in substitute(str(x), ctx["vars"], ctx["now"]).replace("\r\n", "\n").split("\n")]
    if len(lines) > MAX_LINES:
        raise LabelError(f"Text: maximal {MAX_LINES} Zeilen")
    if any(len(x) > MAX_TEXT for x in lines):
        raise LabelError(f"Text: maximal {MAX_TEXT} Zeichen pro Zeile")
    while len(lines) > 1 and not lines[-1].strip():
        lines.pop()
    if not any(x.strip() for x in lines):
        return None

    bold, italic = bool(b.get("bold")), bool(b.get("italic"))
    path, fake_bold, fake_italic = fonts.resolve(b.get("font"), bold, italic)
    align = _choice(b.get("align"), ("left", "center", "right"), "left", "align")
    spacing = _num(b.get("spacing"), 1.0, 0.6, 3.0, "spacing")
    rotate = int(_num(b.get("rotate"), 0, 0, 270, "rotate", int))
    if rotate not in (0, 90, 180, 270):
        raise LabelError("'rotate' muss 0, 90, 180 oder 270 sein")
    size_pt = _num(b.get("size"), 0, 0, 200, "size")
    args = (lines, path, None, fake_bold, fake_italic, bool(b.get("underline")),
            bool(b.get("strike")), align, spacing)

    def render(px):
        a = list(args)
        a[2] = px
        return _render_text(*a)

    def extent(img):
        return img.width if rotate in (90, 270) else img.height

    if size_pt:
        img = render(max(4, round(size_pt * PT_TO_DOTS)))
        if extent(img) > avail:
            warnings.append(f"Text „{lines[0][:20]}“ ist zu groß für das Band und wird abgeschnitten")
    else:
        lo, hi = 4, max(5, avail * 2)
        best = None
        while lo <= hi:
            mid = (lo + hi) // 2
            img = render(mid)
            if extent(img) <= avail:
                best, lo = img, mid + 1
            else:
                hi = mid - 1
        img = best if best is not None else render(4)
    if rotate:
        img = img.rotate(rotate, expand=True, fillcolor=WHITE)
    return img


# --------------------------------------------------------------------------- #
# Barcode / QR
# --------------------------------------------------------------------------- #
def barcode_block(b: dict, avail: int, ctx: dict, warnings: list) -> Image.Image:
    import barcode as pybarcode  # noqa: PLC0415
    from barcode.errors import BarcodeError  # noqa: PLC0415

    kind = _choice(b.get("symbology"), tuple(BARCODES), "code128", "symbology")
    data = substitute(str(b.get("data", "")), ctx["vars"], ctx["now"]).strip()
    if not data:
        return None
    module = int(_num(b.get("module"), 2, 1, 8, "module", int))
    height_pct = _num(b.get("height"), 100, 20, 100, "height")
    show_text = b.get("show_text", True)
    quiet = b.get("quiet", True)

    try:
        code = pybarcode.get_barcode_class(kind)(data)
        modules = "".join(code.build())
        human = code.get_fullcode()
    except (BarcodeError, ValueError, TypeError, KeyError) as err:
        raise LabelError(f"Barcode ({BARCODES[kind]}): {err}") from None

    bar_area = max(8, round(avail * height_pct / 100))
    text_img = None
    if show_text:
        th = max(8, round(bar_area * 0.22))
        path, _, _ = fonts.resolve("DejaVu Sans Mono", False, False) if "DejaVu Sans Mono" in fonts.scan() \
            else fonts.resolve(None, False, False)
        text_img = _render_text([human], path, max(6, round(th * 1.05)), False, False, False, False,
                                "center", 1.0)
        if text_img.height > th + 4:
            text_img = text_img.resize((text_img.width * th // text_img.height, th))
        bar_h = bar_area - text_img.height - 1
    else:
        bar_h = bar_area
    if bar_h < 6:
        raise LabelError("Barcode: Band zu schmal – Klartext ausblenden oder breiteres Band nehmen")

    qz = 10 * module if quiet else 0
    width = len(modules) * module + 2 * qz
    img = _blank(width, bar_area)
    draw = ImageDraw.Draw(img)
    for i, bit in enumerate(modules):
        if bit == "1":
            x = qz + i * module
            draw.rectangle([x, 0, x + module - 1, bar_h - 1], fill=BLACK)
    if text_img is not None:
        if text_img.width > width:
            text_img = text_img.resize((width, max(1, text_img.height * width // text_img.width)))
        img.paste(text_img, ((width - text_img.width) // 2, bar_area - text_img.height))
    if module == 1:
        warnings.append("Barcode mit 1 Punkt Modulbreite ist evtl. schlecht lesbar")
    return img


def qr_block(b: dict, avail: int, ctx: dict, warnings: list) -> Image.Image:
    import qrcode  # noqa: PLC0415
    from qrcode.exceptions import DataOverflowError  # noqa: PLC0415

    data = substitute(str(b.get("data", "")), ctx["vars"], ctx["now"])
    if not data:
        return None
    if len(data) > 2000:
        raise LabelError("QR-Code: maximal 2000 Zeichen")
    ecc = _choice(b.get("ecc"), tuple(QR_ECC), "M", "ecc")
    border = int(_num(b.get("border"), 1, 0, 4, "border", int))
    size_pct = _num(b.get("size"), 100, 20, 100, "size")
    qr = qrcode.QRCode(error_correction=QR_ECC[ecc], border=border)
    qr.add_data(data)
    try:
        qr.make(fit=True)
    except DataOverflowError:
        raise LabelError("QR-Code: zu viele Daten") from None
    matrix = qr.get_matrix()
    n = len(matrix)
    target = round(avail * size_pct / 100)
    module = target // n
    if module < 1:
        raise LabelError(f"QR-Code passt nicht auf das Band ({n} Module, nur {target} Punkte) – "
                         "weniger Text, niedrigere Fehlerkorrektur oder breiteres Band")
    if module == 1:
        warnings.append("QR-Code hat nur 1 Punkt pro Modul – evtl. schlecht lesbar")
    img = _blank(n * module, n * module)
    draw = ImageDraw.Draw(img)
    for y, row in enumerate(matrix):
        for x, bit in enumerate(row):
            if bit:
                draw.rectangle([x * module, y * module, (x + 1) * module - 1, (y + 1) * module - 1],
                               fill=BLACK)
    return img


# --------------------------------------------------------------------------- #
# Bild
# --------------------------------------------------------------------------- #
_DATA_URL = re.compile(r"^data:image/[\w.+-]+;base64,(.+)$", re.S)
MAX_IMAGE_BYTES = 6 * 1024 * 1024


def open_image_bytes(raw: bytes) -> Image.Image:
    if len(raw) > MAX_IMAGE_BYTES * 2:
        raise LabelError("Bild: maximal 12 MB")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:  # noqa: BLE001
        hint = "" if HEIF else " (HEIC wird auf diesem System nicht unterstützt)"
        raise LabelError("Bild: Format nicht erkannt" + hint) from None
    if img.width * img.height > 60_000_000:
        raise LabelError("Bild: zu groß")
    return ImageOps.exif_transpose(img)


def image_to_data_url(img: Image.Image, max_side: int = 1200) -> str:
    """Für den Editor: verkleinert, Transparenz auf Weiß, als PNG-data:-URL."""
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def decode_image(src: str) -> Image.Image:
    m = _DATA_URL.match(src or "")
    if not m:
        raise LabelError("Bild: data:image/…;base64-URL erwartet")
    try:
        raw = base64.b64decode(m.group(1), validate=False)
    except (binascii.Error, ValueError):
        raise LabelError("Bild: ungültige Base64-Daten") from None
    if len(raw) > MAX_IMAGE_BYTES:
        raise LabelError("Bild: maximal 6 MB")
    return open_image_bytes(raw)


def image_block(b: dict, avail: int, ctx: dict, warnings: list) -> Image.Image:
    if not b.get("src"):
        return None
    img = decode_image(b["src"])
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    img = img.convert("L")
    rotate = int(_num(b.get("rotate"), 0, 0, 270, "rotate", int))
    if rotate:
        img = img.rotate(rotate, expand=True, fillcolor=WHITE)
    if b.get("trim", True):
        bbox = ImageOps.invert(img).point(lambda v: 255 if v > 10 else 0).getbbox()
        if bbox:
            img = img.crop(bbox)
    scale = _num(b.get("scale"), 100, 10, 100, "scale")
    h = max(1, round(avail * scale / 100))
    w = max(1, round(img.width * h / img.height))
    if w > P.mm_to_dots(MAX_LENGTH_MM):
        raise LabelError("Bild: zu breit")
    img = img.resize((w, h), Image.Resampling.LANCZOS)
    contrast = _num(b.get("contrast"), 0, -100, 100, "contrast")
    if contrast:
        factor = 1 + contrast / 100
        img = img.point(lambda v: max(0, min(255, round((v - 128) * factor + 128))))
    if b.get("dither", False):
        img = img.convert("1").convert("L")
    else:
        t = _num(b.get("threshold"), 50, 1, 99, "threshold") * 255 / 100
        img = img.point(lambda v: BLACK if v < t else WHITE)
    if b.get("invert_image"):
        img = ImageOps.invert(img)
    return img


# --------------------------------------------------------------------------- #
# Symbole
# --------------------------------------------------------------------------- #
ICON_DIR = os.path.join(os.path.dirname(__file__), "icons")
ICON_FONT = os.path.join(ICON_DIR, "mdi-subset.ttf")
_icons: dict | None = None


def icons() -> dict:
    """{name: {"label": "Drucker", "cp": 0xF042A}} aus icons/icons.json."""
    global _icons
    if _icons is None:
        with open(os.path.join(ICON_DIR, "icons.json"), encoding="utf-8") as fh:
            _icons = json.load(fh)
    return _icons


# Eigene Symbole: {id: {"label": "Firmenlogo", "path": "/data/icons/….png"}}, gesetzt vom Server
_custom_icons: dict = {}


def set_custom_icons(items: dict):
    global _custom_icons
    _custom_icons = dict(items)


def icon_label(name: str) -> str:
    return (_custom_icons.get(name) or icons().get(name) or {}).get("label", "")


def _otsu(hist: list[int]) -> int:
    """Schwelle, die Hell und Dunkel am besten trennt (Verfahren von Otsu)."""
    total, total_sum = sum(hist), sum(i * n for i, n in enumerate(hist))
    best, threshold, n_dark, sum_dark = -1.0, 127, 0, 0
    for i, n in enumerate(hist[:-1]):
        n_dark += n
        sum_dark += i * n
        n_light = total - n_dark
        if not n_dark or not n_light:
            continue
        diff = sum_dark / n_dark - (total_sum - sum_dark) / n_light
        score = n_dark * n_light * diff * diff
        if score > best:
            best, threshold = score, i
    return threshold


def make_icon(img: Image.Image, max_side: int = 512) -> Image.Image:
    """Beliebiges Bild in ein schwarz-weißes, zugeschnittenes Symbol umwandeln."""
    img = img.convert("RGBA")
    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    alpha = img.getchannel("A")
    white = Image.new("RGBA", img.size, (255, 255, 255, 255))
    gray = Image.alpha_composite(white, img).convert("L")
    if gray.getextrema()[0] > 225 and alpha.getextrema()[0] < 128:
        gray = ImageOps.invert(alpha)  # weißes Symbol auf durchsichtigem Grund: die Form zählt
    if gray.getextrema()[1] - gray.getextrema()[0] < 8:
        if gray.getextrema()[0] > 127:
            raise LabelError("Symbol: Im Bild ist nichts zu erkennen")
        return Image.new("L", gray.size, BLACK)
    limit = _otsu(gray.histogram())
    out = gray.point(lambda v: BLACK if v <= limit else WHITE)
    return out.crop(ImageOps.invert(out).getbbox())


def icon_image(name: str, height: int) -> Image.Image:
    own = _custom_icons.get(name)
    if own:
        try:
            with Image.open(own["path"]) as src:
                img = src.convert("L")
        except OSError:
            raise LabelError(f"Symbol '{own['label']}' kann nicht gelesen werden") from None
        size = (max(1, round(img.width * height / img.height)), height)
        return img.resize(size, Image.Resampling.LANCZOS).point(lambda v: BLACK if v < 128 else WHITE)
    info = icons().get(name)
    if not info:
        raise LabelError(f"Symbol '{name}' gibt es nicht")
    from PIL import ImageFont  # noqa: PLC0415
    size = max(4, height)
    font = ImageFont.truetype(ICON_FONT, size)
    glyph = chr(info["cp"])
    box = font.getbbox(glyph)
    img = _blank(box[2] - box[0] + 2, box[3] - box[1] + 2)
    ImageDraw.Draw(img).text((1 - box[0], 1 - box[1]), glyph, font=font, fill=BLACK)
    bbox = ImageOps.invert(img).getbbox()
    if bbox:
        img = img.crop(bbox)
    if img.height != height:
        img = img.resize((max(1, round(img.width * height / img.height)), height), Image.Resampling.LANCZOS)
    return img.point(lambda v: BLACK if v < 128 else WHITE)


def icon_block(b: dict, avail: int, ctx: dict, warnings: list) -> Image.Image:
    name = substitute(str(b.get("icon", "")), ctx["vars"], ctx["now"]).strip()
    if not name:
        return None
    scale = _num(b.get("scale"), 100, 10, 100, "scale")
    return icon_image(name, max(4, round(avail * scale / 100)))


# --------------------------------------------------------------------------- #
# Tabelle: Zeilen übereinander
# --------------------------------------------------------------------------- #
MAX_ROWS = 6
ROW_KINDS = ("text", "barcode", "qr", "icon")


def stack_block(b: dict, avail: int, ctx: dict, warnings: list) -> Image.Image:
    rows = b.get("rows") or []
    if not isinstance(rows, list) or not rows:
        return None
    if len(rows) > MAX_ROWS:
        raise LabelError(f"Tabelle: maximal {MAX_ROWS} Zeilen")
    border = _choice(b.get("border"), ("none", "lines", "grid"), "grid", "border")
    bw = int(_num(b.get("line_width"), 2, 1, 8, "line_width", int)) if border != "none" else 0
    n = len(rows)
    lines_total = bw * (n + 1 if border == "grid" else n - 1)
    room = avail - lines_total
    weights = [_num(r.get("weight") if isinstance(r, dict) else None, 1, 0.2, 5, "weight") for r in rows]
    if room < 6 * n:
        raise LabelError("Tabelle: zu viele Zeilen für dieses Band")
    heights = [int(room * w / sum(weights)) for w in weights]
    heights[-1] += room - sum(heights)

    contents = []
    for i, (r, h) in enumerate(zip(rows, heights)):
        if not isinstance(r, dict):
            raise LabelError(f"Tabelle, Zeile {i + 1}: JSON-Objekt erwartet")
        kind = _choice(r.get("kind"), ROW_KINDS, "text", "kind")
        pad = max(1, h // 8) if kind == "text" else 1
        inner = max(4, h - 2 * pad)
        if kind == "text":
            sub = {k: r.get(k) for k in ("text", "font", "bold", "italic", "underline", "size")}
            sub["align"] = "center"
            img = text_block(sub, inner, ctx, warnings)
        elif kind == "barcode":
            img = barcode_block({"symbology": r.get("symbology") or "code128", "data": r.get("text", ""),
                                 "module": r.get("module") or 2, "show_text": r.get("show_text", True),
                                 "quiet": False}, inner, ctx, warnings)
        elif kind == "qr":
            img = qr_block({"data": r.get("text", ""), "border": 0}, inner, ctx, warnings)
        else:
            img = icon_block({"icon": r.get("text", "")}, inner, ctx, warnings)
        if img is not None and img.height > h:
            img = img.crop((0, (img.height - h) // 2, img.width, (img.height - h) // 2 + h))
        contents.append((r, img))

    pad_x = max(4, avail // 12)
    width_mm = _num(b.get("width"), 0, 0, 300, "width")
    content_w = max([img.width for _, img in contents if img is not None] or [1]) + 2 * pad_x
    width = content_w
    if width_mm:
        width = P.mm_to_dots(width_mm)
        if width < content_w:
            warnings.append(f"Tabelle: Inhalt ist breiter als {width_mm:g} mm und wird abgeschnitten")
    out = _blank(width, avail)
    draw = ImageDraw.Draw(out)
    y = bw if border == "grid" else 0
    for i, ((r, img), h) in enumerate(zip(contents, heights)):
        if r.get("invert"):
            draw.rectangle([0, y, width - 1, y + h - 1], fill=BLACK)
        if img is not None:
            align = _choice(r.get("align"), ("left", "center", "right"), "center", "align")
            if align == "left":
                x = pad_x
            elif align == "right":
                x = width - pad_x - img.width
            else:
                x = (width - img.width) // 2
            if r.get("invert"):
                img = ImageOps.invert(img)
                out.paste(img, (x, y + (h - img.height) // 2), mask=img)
            else:
                out.paste(img, (x, y + (h - img.height) // 2))
        y += h
        if border != "none" and i < n - 1:
            draw.rectangle([0, y, width - 1, y + bw - 1], fill=BLACK)
            y += bw
    if border == "grid":
        draw.rectangle([0, 0, width - 1, avail - 1], outline=BLACK, width=bw)
    return out


# --------------------------------------------------------------------------- #
# Etikett zusammensetzen
# --------------------------------------------------------------------------- #
def spacer_block(b, avail, ctx, warnings):
    return _blank(P.mm_to_dots(_num(b.get("width"), 3, 0.5, 200, "width")), avail)


def number_block(b, avail, ctx, warnings):
    if not b.get("show", True):
        return None
    digits = _num(b.get("digits"), 1, 1, 9, "digits", int)
    fmt = f"{{n:0{digits}d}}" if digits > 1 else "{n}"
    variables = {"n": _num(b.get("start"), 1, -999999, 999999, "start", int), **ctx["vars"]}
    text = f"{b.get('prefix') or ''}{fmt}{b.get('suffix') or ''}"
    return text_block({**b, "text": text, "lines": None}, avail, {**ctx, "vars": variables}, warnings)


def line_block(b, avail, ctx, warnings):
    thick = int(_num(b.get("thickness"), 2, 1, 20, "thickness", int))
    pad = P.mm_to_dots(_num(b.get("padding"), 1, 0, 20, "padding"))
    img = _blank(thick + 2 * pad, avail)
    ImageDraw.Draw(img).rectangle([pad, 0, pad + thick - 1, avail - 1], fill=BLACK)
    return img


RENDERERS = {
    "text": text_block,
    "barcode": barcode_block,
    "qr": qr_block,
    "image": image_block,
    "spacer": spacer_block,
    "line": line_block,
    "icon": icon_block,
    "number": number_block,
    "stack": stack_block,
}


def render(label: dict, tape_mm: int, variables: dict | None = None,
           now: dt.datetime | None = None) -> Rendered:
    if not isinstance(label, dict):
        raise LabelError("Etikett muss ein JSON-Objekt sein")
    if tape_mm not in P.TAPE_GEOMETRY:
        raise LabelError(f"Unbekannte Bandbreite: {tape_mm} mm")
    blocks = label.get("blocks") or []
    if not isinstance(blocks, list) or len(blocks) > MAX_BLOCKS:
        raise LabelError(f"'blocks' muss eine Liste mit höchstens {MAX_BLOCKS} Einträgen sein")

    height = P.printable_dots(tape_mm)
    warnings: list[str] = []
    ctx = {"vars": variables or {}, "now": now or dt.datetime.now()}

    frame = _choice(label.get("frame"), ("none", "box", "round"), "none", "frame")
    frame_w = int(_num(label.get("frame_width"), 2, 1, 10, "frame_width", int)) if frame != "none" else 0
    inner_pad = frame_w + 2 if frame != "none" else 0
    avail = height - 2 * inner_pad
    if avail < 6:
        raise LabelError("Rahmen ist für dieses Band zu dick")
    gap = P.mm_to_dots(_num(label.get("gap"), 2, 0, 50, "gap"))
    margin_mm = _num(label.get("margin"), 2, 0, 30, "margin")
    length_mm = _num(label.get("length"), 0, 0, MAX_LENGTH_MM, "length")
    align = _choice(label.get("align"), ("left", "center", "right"), "center", "align")
    valign_default = "center"

    parts = []
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            raise LabelError(f"Block {i + 1}: JSON-Objekt erwartet")
        kind = b.get("type")
        if kind not in RENDERERS:
            raise LabelError(f"Block {i + 1}: unbekannter Typ '{kind}'")
        if b.get("hidden"):
            continue
        img = RENDERERS[kind](b, avail, ctx, warnings)
        if img is None:
            continue
        if b.get("invert"):
            img = _invert_block(img, max(2, avail // 10))
        valign = _choice(b.get("valign"), ("top", "center", "bottom"), valign_default, "valign")
        parts.append((img, valign))

    content_w = sum(img.width for img, _ in parts) + gap * max(0, len(parts) - 1)
    content_w = max(content_w, 1)
    inner_w = content_w
    if length_mm:
        target = P.mm_to_dots(length_mm - 2 * margin_mm) - 2 * inner_pad
        if target < content_w:
            warnings.append(f"Inhalt ist länger als die eingestellte Länge ({length_mm:g} mm) – "
                            "Länge wird automatisch vergrößert")
        else:
            inner_w = target

    if align == "center":
        x = (inner_w - content_w) // 2
    elif align == "right":
        x = inner_w - content_w
    else:
        x = 0

    canvas = _blank(inner_w + 2 * inner_pad, height)
    x += inner_pad
    for img, valign in parts:
        crop_h = min(img.height, avail)
        if img.height > avail:
            img = img.crop((0, (img.height - avail) // 2, img.width, (img.height - avail) // 2 + avail))
        if valign == "top":
            y = inner_pad
        elif valign == "bottom":
            y = inner_pad + avail - crop_h
        else:
            y = inner_pad + (avail - crop_h) // 2
        canvas.paste(img, (x, y))
        x += img.width + gap

    if frame != "none":
        draw = ImageDraw.Draw(canvas)
        box = [0, 0, canvas.width - 1, height - 1]
        if frame == "round":
            draw.rounded_rectangle(box, radius=max(3, height // 5), outline=BLACK, width=frame_w)
        else:
            draw.rectangle(box, outline=BLACK, width=frame_w)

    if label.get("invert"):
        canvas = ImageOps.invert(canvas)

    bw = canvas.point(lambda v: 0 if v < 128 else 255).convert("1")
    result = Rendered(image=bw, tape_mm=tape_mm, margin_mm=margin_mm, warnings=warnings)
    if not parts:
        warnings.append("Das Etikett ist leer")
    return result


def join_strip(pages: list[Rendered], line: bool = True) -> Rendered:
    """Mehrere Etiketten zu einem Streifen: dazwischen der Rand und eine gestrichelte Schnittlinie."""
    if len(pages) == 1:
        return pages[0]
    first = pages[0]
    gap = P.mm_to_dots(first.margin_mm)
    height = first.image.height
    total = sum(p.image.width for p in pages) + (len(pages) - 1) * (2 * gap + 1)
    if P.dots_to_mm(total) > MAX_LENGTH_MM * 3:
        raise LabelError("Streifen ist zu lang (max. 3 m)")
    strip = _blank(total, height)
    draw = ImageDraw.Draw(strip)
    x = 0
    for i, p in enumerate(pages):
        strip.paste(p.image.convert("L"), (x, 0))
        x += p.image.width
        if i < len(pages) - 1:
            x += gap
            if line:
                for y in range(0, height, 6):  # gestrichelt: 3 Punkte Strich, 3 Punkte frei
                    draw.line([x, y, x, min(height - 1, y + 2)], fill=BLACK)
            x += 1 + gap
    warnings = list(dict.fromkeys(w for p in pages for w in p.warnings))
    return Rendered(image=strip.convert("1"), tape_mm=first.tape_mm, margin_mm=first.margin_mm,
                    warnings=warnings)


def preview_png(rendered: Rendered, mirror: bool = False) -> bytes:
    img = rendered.image
    if mirror:
        img = ImageOps.mirror(img.convert("L")).convert("1")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
