"""Brother P-touch Raster-Protokoll (PT-P700 und verwandte 128-Pin/180-dpi-Geräte).

Grundlage: Brother "Software Developer's Manual – Raster Command Reference"
(PT-E550W/P750W/P710BT) sowie die Modelltabellen von ptouch-print und brother_pt.

Dieses Modul ist reine Byte-Logik ohne USB, damit es sich ohne Drucker testen lässt.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DPI = 180
HEAD_PINS = 128
LINE_BYTES = HEAD_PINS // 8
STATUS_LEN = 32
MIN_LENGTH_DOTS = 174  # ca. 24,5 mm: kürzere Etiketten verlängert der Drucker selbst

VENDOR_BROTHER = 0x04F9

# pid: (Name, getestet, braucht Statusabfrage nach Rastermodus-Umschaltung)
SUPPORTED_MODELS = {
    0x2061: ("PT-P700", True, True),
    0x2062: ("PT-P750W", False, True),
    0x2060: ("PT-E550W", False, False),
    0x205F: ("PT-E500", False, False),
    0x205E: ("PT-H500", False, False),
    0x20AF: ("PT-P710BT", False, False),
}

# Geräte, die erkannt, aber so nicht bedient werden können.
KNOWN_UNUSABLE = {
    0x2064: "PT-P700 im Editor-Lite-Modus: Editor-Lite-Taste halten, bis die grüne LED erlischt",
    0x2065: "PT-P750W im Editor-Lite-Modus: Editor-Lite-Taste halten, bis die grüne LED erlischt",
}

# Bandbreite (mm) -> (ungenutzte Pins je Seite, druckbare Pins)
TAPE_GEOMETRY = {
    4: (52, 24),   # 3,5 mm meldet der Drucker als 4
    6: (48, 32),
    9: (39, 50),
    12: (29, 70),
    18: (8, 112),
    24: (0, 128),
}
TAPE_WIDTHS = sorted(TAPE_GEOMETRY)

MEDIA_TYPES = {
    0x00: "Kein Band",
    0x01: "Laminiertes Band (TZe)",
    0x03: "Nicht laminiertes Band",
    0x11: "Schrumpfschlauch (HSe 2:1)",
    0x17: "Schrumpfschlauch (HSe 3:1)",
    0xFF: "Inkompatibles Band",
}

TAPE_COLORS = {
    0x01: ("Weiß", "#ffffff"), 0x02: ("Sonstige", "#dddddd"), 0x03: ("Transparent", "#eef3f6"),
    0x04: ("Rot", "#d32f2f"), 0x05: ("Blau", "#1976d2"), 0x06: ("Gelb", "#fdd835"),
    0x07: ("Grün", "#43a047"), 0x08: ("Schwarz", "#212121"), 0x09: ("Transparent (weiße Schrift)", "#eef3f6"),
    0x20: ("Matt weiß", "#fafafa"), 0x21: ("Matt transparent", "#eef3f6"), 0x22: ("Matt silber", "#bdbdbd"),
    0x23: ("Satin gold", "#c9a227"), 0x24: ("Satin silber", "#c0c0c0"), 0x30: ("Blau (D)", "#1565c0"),
    0x31: ("Rot (D)", "#c62828"), 0x40: ("Fluoreszierend orange", "#ff9800"),
    0x41: ("Fluoreszierend gelb", "#eeff41"), 0x50: ("Beerenpink (S)", "#e91e63"),
    0x51: ("Hellgrau (S)", "#cfd8dc"), 0x52: ("Limettengrün (S)", "#cddc39"), 0x60: ("Gelb (F)", "#ffeb3b"),
    0x61: ("Pink (F)", "#f48fb1"), 0x62: ("Blau (F)", "#64b5f6"), 0x70: ("Weißer Schrumpfschlauch", "#ffffff"),
    0x90: ("Weiß (Flexi-ID)", "#ffffff"), 0x91: ("Gelb (Flexi-ID)", "#fff176"),
    0xF0: ("Reinigungsband", "#eeeeee"), 0xF1: ("Schablone", "#eeeeee"),
}

TEXT_COLORS = {
    0x01: ("Weiß", "#ffffff"), 0x02: ("Sonstige", "#000000"), 0x04: ("Rot", "#d32f2f"),
    0x05: ("Blau", "#1976d2"), 0x08: ("Schwarz", "#000000"), 0x0A: ("Gold", "#c9a227"),
    0x62: ("Blau (F)", "#1976d2"),
}

ERRORS_1 = {0x01: "Kein Band eingelegt", 0x02: "Bandende erreicht", 0x04: "Schneidwerk blockiert",
            0x08: "Akku schwach", 0x40: "Falsches Netzteil"}
ERRORS_2 = {0x01: "Falsches Band", 0x02: "Puffer voll", 0x04: "Übertragungsfehler",
            0x08: "Empfangspuffer voll", 0x10: "Abdeckung offen", 0x20: "Überhitzt"}

STATUS_TYPES = {0x00: "reply", 0x01: "printing_completed", 0x02: "error", 0x04: "turned_off",
                0x05: "notification", 0x06: "phase_change"}


def mm_to_dots(mm: float) -> int:
    return round(mm * DPI / 25.4)


def dots_to_mm(dots: int) -> float:
    return dots * 25.4 / DPI


def printable_dots(tape_mm: int) -> int:
    try:
        return TAPE_GEOMETRY[tape_mm][1]
    except KeyError:
        raise ValueError(f"Unbekannte Bandbreite: {tape_mm} mm") from None


# --------------------------------------------------------------------------- #
# Status
# --------------------------------------------------------------------------- #
@dataclass
class Status:
    raw: bytes
    tape_mm: int
    media_type: int
    tape_color: int
    text_color: int
    status_type: int
    errors: list[str] = field(default_factory=list)

    @classmethod
    def parse(cls, data: bytes) -> "Status":
        data = bytes(data)
        if len(data) < STATUS_LEN or data[0] != 0x80:
            raise ValueError(f"Ungültige Statusantwort ({len(data)} Bytes)")
        errors = [msg for bit, msg in ERRORS_1.items() if data[8] & bit]
        errors += [msg for bit, msg in ERRORS_2.items() if data[9] & bit]
        return cls(raw=data, tape_mm=data[10], media_type=data[11], tape_color=data[24],
                   text_color=data[25], status_type=data[18], errors=errors)

    def to_dict(self) -> dict:
        tape_color = TAPE_COLORS.get(self.tape_color, ("Unbekannt", "#ffffff"))
        text_color = TEXT_COLORS.get(self.text_color, ("Unbekannt", "#000000"))
        return {
            "tape_mm": self.tape_mm,
            "tape_label": "3,5 mm" if self.tape_mm == 4 else f"{self.tape_mm} mm",
            "printable_dots": TAPE_GEOMETRY.get(self.tape_mm, (0, 0))[1],
            "media_type": MEDIA_TYPES.get(self.media_type, f"Unbekannt (0x{self.media_type:02x})"),
            "tape_color": tape_color[0],
            "tape_color_hex": tape_color[1],
            "text_color": text_color[0],
            "text_color_hex": text_color[1],
            "status_type": STATUS_TYPES.get(self.status_type, hex(self.status_type)),
            "errors": self.errors,
        }


def fake_status(tape_mm: int = 12, tape_color: int = 0x01, text_color: int = 0x08,
                status_type: int = 0x00, err1: int = 0, err2: int = 0) -> bytes:
    """Eine Statusantwort, wie sie der Drucker schickt (für Tests und Trockenlauf)."""
    data = bytearray(STATUS_LEN)
    data[0], data[1], data[2], data[3] = 0x80, 0x20, ord("B"), ord("0")
    data[4] = 0x67  # Modellcode PT-P700
    data[8], data[9] = err1, err2
    data[10] = tape_mm
    data[11] = 0x01
    data[18] = status_type
    data[24], data[25] = tape_color, text_color
    return bytes(data)


# --------------------------------------------------------------------------- #
# Befehle
# --------------------------------------------------------------------------- #
INVALIDATE = b"\x00" * 100
INITIALIZE = b"\x1b\x40"
STATUS_REQUEST = b"\x1b\x69\x53"
RASTER_MODE = b"\x1b\x69\x61\x01"
NOTIFY_ON = b"\x1b\x69\x21\x00"
COMPRESSION_TIFF = b"\x4d\x02"
ZERO_LINE = b"\x5a"
PRINT = b"\x0c"             # Seite drucken, weitere folgen
PRINT_AND_FEED = b"\x1a"    # letzte Seite drucken

CUT_MODES = ("full", "half", "chain", "none")


def print_info(tape_mm: int, raster_lines: int, first_page: bool) -> bytes:
    # 1B 69 7A n1..n10: n1 = gültige Felder (0x80 Recover, 0x04 Breite)
    return (b"\x1b\x69\x7a" + bytes([0x84, 0x00, tape_mm, 0x00])
            + raster_lines.to_bytes(4, "little") + bytes([0x00 if first_page else 0x01, 0x00]))


def various_mode(auto_cut: bool, mirror: bool = False) -> bytes:
    return b"\x1b\x69\x4d" + bytes([(0x40 if auto_cut else 0) | (0x80 if mirror else 0)])


def advanced_mode(half_cut: bool, chain: bool) -> bytes:
    # Bit 2: Halbschnitt, Bit 3: KEIN Kettendruck (=Vorschub + Schnitt am Ende)
    return b"\x1b\x69\x4b" + bytes([(0x04 if half_cut else 0) | (0x00 if chain else 0x08)])


def cut_every(n: int = 1) -> bytes:
    return b"\x1b\x69\x41" + bytes([max(1, min(99, n))])


def margin(dots: int) -> bytes:
    return b"\x1b\x69\x64" + max(0, dots).to_bytes(2, "little")


def packbits(data: bytes) -> bytes:
    """TIFF-PackBits-Kompression einer Rasterzeile."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        # Wiederholung suchen
        run = 1
        while i + run < n and run < 128 and data[i + run] == data[i]:
            run += 1
        if run >= 2:
            out.append((257 - run) & 0xFF)
            out.append(data[i])
            i += run
            continue
        # Literale sammeln, bis eine Wiederholung >= 2 beginnt
        start = i
        i += 1
        while i < n and i - start < 128:
            if i + 1 < n and data[i] == data[i + 1]:
                break
            i += 1
        out.append(i - start - 1)
        out += data[start:i]
    return bytes(out)


def unpackbits(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        h = data[i]
        i += 1
        if h < 128:
            out += data[i:i + h + 1]
            i += h + 1
        elif h > 128:
            out += bytes([data[i]]) * (257 - h)
            i += 1
    return bytes(out)


def raster_lines(columns: list[bytes]) -> bytes:
    out = bytearray()
    for line in columns:
        if not any(line):
            out += ZERO_LINE
        else:
            packed = packbits(line)
            out += b"\x47" + len(packed).to_bytes(2, "little") + packed
    return bytes(out)


def image_to_columns(img, tape_mm: int) -> list[bytes]:
    """1-Bit-Bild (Höhe = druckbare Pins) in Rasterzeilen umwandeln.

    Eine Rasterzeile ist eine Spalte des Etiketts. Bildzeile 0 (oben) landet auf
    dem höchstwertigen Bit des ersten Bytes, das Bild wird auf dem Druckkopf
    zentriert. Das entspricht der Abbildung von ptouch-print und brother_pt.
    """
    pad, dots = TAPE_GEOMETRY[tape_mm]
    if img.height != dots:
        raise ValueError(f"Bildhöhe {img.height} passt nicht zu {tape_mm} mm Band ({dots} Pins)")
    img = img.convert("1")
    width = img.width
    px = img.load()
    columns = []
    for x in range(width):
        value = 0
        for y in range(dots):
            if px[x, y] == 0:  # schwarz = drucken
                value |= 1 << (HEAD_PINS - 1 - pad - y)
        columns.append(value.to_bytes(LINE_BYTES, "big"))
    return columns


@dataclass
class JobOptions:
    tape_mm: int
    cut: str = "full"          # full | half | chain | none
    margin_mm: float = 2.0      # Vorschub vor/nach dem Druck (Brother: "Rand")
    mirror: bool = False


def build_job(pages: list[list[bytes]], opts: JobOptions) -> bytes:
    """Kompletten Druckauftrag für ein oder mehrere Etiketten erzeugen."""
    if not pages:
        raise ValueError("Keine Seiten")
    if opts.cut not in CUT_MODES:
        raise ValueError(f"Unbekannter Schnittmodus: {opts.cut}")
    auto_cut = opts.cut in ("full", "half", "chain")
    out = bytearray(INVALIDATE + INITIALIZE + RASTER_MODE + NOTIFY_ON)
    for index, columns in enumerate(pages):
        last = index == len(pages) - 1
        out += print_info(opts.tape_mm, len(columns), index == 0)
        out += various_mode(auto_cut, opts.mirror)
        if auto_cut:
            out += cut_every(1)
        out += advanced_mode(half_cut=opts.cut == "half", chain=opts.cut == "chain")
        out += margin(mm_to_dots(opts.margin_mm))
        out += COMPRESSION_TIFF
        out += raster_lines(columns)
        out += PRINT_AND_FEED if last else PRINT
    return bytes(out)


def split_job_header(job: bytes) -> tuple[bytes, bytes]:
    """Für Drucker mit Statusantwort nach der Rastermodus-Umschaltung (P700):
    Teil bis einschließlich Umschaltung und den Rest getrennt zurückgeben."""
    head = INVALIDATE + INITIALIZE + RASTER_MODE
    if not job.startswith(head):
        return b"", job
    return head, job[len(head):]


def decode_job(job: bytes) -> dict:
    """Druckauftrag zurückparsen (für Tests und das Debug-Log)."""
    i = 0
    pages, current, info = [], [], {}
    commands = []
    while i < len(job):
        b = job[i]
        if b == 0x00:
            i += 1
            continue
        if job[i:i + 2] == b"\x1b\x40":
            commands.append("init"); i += 2
        elif job[i:i + 3] == b"\x1b\x69\x61":
            commands.append("raster_mode"); i += 4
        elif job[i:i + 3] == b"\x1b\x69\x21":
            commands.append("notify"); i += 4
        elif job[i:i + 3] == b"\x1b\x69\x7a":
            p = job[i + 3:i + 13]
            info = {"tape_mm": p[2], "lines": int.from_bytes(p[4:8], "little"), "page": p[8]}
            commands.append(("print_info", info)); i += 13
        elif job[i:i + 3] == b"\x1b\x69\x4d":
            commands.append(("mode", job[i + 3])); i += 4
        elif job[i:i + 3] == b"\x1b\x69\x41":
            commands.append(("cut_every", job[i + 3])); i += 4
        elif job[i:i + 3] == b"\x1b\x69\x4b":
            commands.append(("advanced", job[i + 3])); i += 4
        elif job[i:i + 3] == b"\x1b\x69\x64":
            commands.append(("margin", int.from_bytes(job[i + 3:i + 5], "little"))); i += 5
        elif job[i:i + 2] == b"\x4d\x02":
            commands.append("tiff"); i += 2
        elif b == 0x5A:
            current.append(bytes(LINE_BYTES)); i += 1
        elif b == 0x47:
            n = int.from_bytes(job[i + 1:i + 3], "little")
            current.append(unpackbits(job[i + 3:i + 3 + n])); i += 3 + n
        elif b in (0x0C, 0x1A):
            pages.append({"info": info, "columns": current, "last": b == 0x1A})
            commands.append("print_feed" if b == 0x1A else "print")
            current = []; i += 1
        else:
            raise ValueError(f"Unbekanntes Byte 0x{b:02x} an Position {i}")
    return {"pages": pages, "commands": commands}
