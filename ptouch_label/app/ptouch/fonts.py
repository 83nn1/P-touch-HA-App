"""Schriften finden (ohne fontconfig): TTF/OTF in Systemordnern und im Upload-Ordner."""

from __future__ import annotations

import glob
import logging
import os
import threading

from PIL import ImageFont

log = logging.getLogger("ptouch.fonts")

SYSTEM_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts"]
DEFAULT_FAMILY = "DejaVu Sans"

_lock = threading.Lock()
_cache: dict[str, dict[str, str]] | None = None
_extra_dirs: list[str] = []


def set_extra_dirs(dirs: list[str]):
    global _cache
    _extra_dirs[:] = dirs
    _cache = None


def _style_key(style: str) -> str:
    s = style.lower()
    bold = any(w in s for w in ("bold", "black", "heavy", "fett"))
    italic = any(w in s for w in ("italic", "oblique", "kursiv"))
    if bold and italic:
        return "bolditalic"
    if bold:
        return "bold"
    if italic:
        return "italic"
    if s in ("regular", "normal", "book", "roman", "medium", ""):
        return "regular"
    return s  # z. B. "condensed", "light" – eigener Eintrag


def scan() -> dict[str, dict[str, str]]:
    """{Familie: {Stil: Pfad}} – Stil ist regular/bold/italic/bolditalic oder ein Sondername."""
    global _cache
    with _lock:
        if _cache is not None:
            return _cache
        families: dict[str, dict[str, str]] = {}
        for base in SYSTEM_DIRS + _extra_dirs:
            for path in sorted(glob.glob(os.path.join(base, "**", "*"), recursive=True)):
                if not path.lower().endswith((".ttf", ".otf", ".ttc")):
                    continue
                try:
                    family, style = ImageFont.truetype(path, 10).getname()
                except OSError:
                    continue
                if not family:
                    continue
                key = _style_key(style or "")
                if key not in ("regular", "bold", "italic", "bolditalic"):
                    # Sonderschnitte als eigene Familie anbieten, z. B. "DejaVu Sans Condensed"
                    family = f"{family} {style}".strip()
                    key = "regular"
                families.setdefault(family, {}).setdefault(key, path)
        _cache = dict(sorted(families.items(), key=lambda kv: kv[0].lower()))
        log.debug("%d Schriftfamilien gefunden", len(_cache))
        return _cache


def families() -> list[dict]:
    return [{"family": fam, "styles": sorted(styles)} for fam, styles in scan().items()]


def resolve(family: str | None, bold: bool, italic: bool) -> tuple[str, bool, bool]:
    """Pfad zur passenden Datei und ob Fett/Kursiv künstlich erzeugt werden muss."""
    fams = scan()
    styles = fams.get(family or "") or fams.get(DEFAULT_FAMILY)
    if styles is None:
        if not fams:
            raise RuntimeError("Keine Schriften installiert")
        styles = next(iter(fams.values()))
    wanted = ("bold" if bold else "") + ("italic" if italic else "") or "regular"
    if wanted in styles:
        return styles[wanted], False, False
    if bold and italic:
        if "bold" in styles:
            return styles["bold"], False, True
        if "italic" in styles:
            return styles["italic"], True, False
    base = styles.get("regular") or next(iter(styles.values()))
    return base, bold, italic


_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def load(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    font = _font_cache.get(key)
    if font is None:
        if len(_font_cache) > 512:
            _font_cache.clear()
        font = _font_cache[key] = ImageFont.truetype(path, size)
    return font
