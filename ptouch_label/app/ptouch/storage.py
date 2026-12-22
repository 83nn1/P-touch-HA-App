"""Vorlagen und Druckverlauf als JSON unter /data (bleibt bei Updates erhalten)."""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid

_lock = threading.RLock()
MAX_HISTORY = 30
MAX_ICONS = 300
MAX_TEMPLATE_BYTES = 8 * 1024 * 1024


class StorageError(ValueError):
    pass


def slugify(name: str) -> str:
    s = name.strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:60]


class Storage:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.tpl_dir = os.path.join(data_dir, "templates")
        self.font_dir = os.path.join(data_dir, "fonts")
        self.icon_dir = os.path.join(data_dir, "icons")
        self.icon_file = os.path.join(self.icon_dir, "index.json")
        self.history_file = os.path.join(data_dir, "history.json")
        os.makedirs(self.tpl_dir, exist_ok=True)
        os.makedirs(self.font_dir, exist_ok=True)
        os.makedirs(self.icon_dir, exist_ok=True)

    @staticmethod
    def _write_json(path: str, data):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, path)

    # -- Vorlagen ------------------------------------------------------------ #
    def list_templates(self) -> list[dict]:
        out = []
        for fn in sorted(os.listdir(self.tpl_dir)):
            if not fn.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.tpl_dir, fn), encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                continue
            out.append({"id": fn[:-5], "name": data.get("name", fn[:-5]),
                        "updated": data.get("updated"), "variables": data.get("variables", [])})
        return sorted(out, key=lambda t: t["name"].lower())

    def get_template(self, tpl_id: str) -> dict:
        path = os.path.join(self.tpl_dir, slugify(tpl_id) + ".json")
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            raise StorageError(f"Vorlage '{tpl_id}' nicht gefunden") from None

    def save_template(self, name: str, label: dict, variables: list | None = None) -> dict:
        tpl_id = slugify(name or "")
        if not tpl_id:
            raise StorageError("Name der Vorlage fehlt")
        data = {"name": name.strip()[:80], "label": label, "updated": int(time.time()),
                "variables": variables or []}
        if len(json.dumps(data)) > MAX_TEMPLATE_BYTES:
            raise StorageError("Vorlage ist zu groß (Bilder verkleinern)")
        with _lock:
            self._write_json(os.path.join(self.tpl_dir, tpl_id + ".json"), data)
        return {"id": tpl_id, **data}

    def delete_template(self, tpl_id: str):
        path = os.path.join(self.tpl_dir, slugify(tpl_id) + ".json")
        try:
            os.remove(path)
        except FileNotFoundError:
            raise StorageError(f"Vorlage '{tpl_id}' nicht gefunden") from None

    # -- Eigene Symbole ------------------------------------------------------ #
    def _icon_index(self) -> dict:
        try:
            with open(self.icon_file, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def icons(self) -> dict:
        """{id: {"label", "path"}}, alphabetisch."""
        items = {k: {"label": v, "path": os.path.join(self.icon_dir, k + ".png")}
                 for k, v in self._icon_index().items()}
        return dict(sorted(items.items(), key=lambda kv: kv[1]["label"].lower()))

    def add_icon(self, label: str, img) -> str:
        label = label.strip()[:40] or "Symbol"
        icon_id = f"eigen_{slugify(label)[:30]}_{uuid.uuid4().hex[:6]}"
        with _lock:
            index = self._icon_index()
            if len(index) >= MAX_ICONS:
                raise StorageError(f"Maximal {MAX_ICONS} eigene Symbole")
            img.save(os.path.join(self.icon_dir, icon_id + ".png"), "PNG")
            self._write_json(self.icon_file, {**index, icon_id: label})
        return icon_id

    def delete_icon(self, icon_id: str):
        with _lock:
            index = self._icon_index()
            if icon_id not in index:
                raise StorageError("Symbol nicht gefunden")
            del index[icon_id]
            self._write_json(self.icon_file, index)
            try:
                os.remove(os.path.join(self.icon_dir, icon_id + ".png"))
            except FileNotFoundError:
                pass

    # -- Verlauf ------------------------------------------------------------- #
    def history(self) -> list[dict]:
        try:
            with open(self.history_file, encoding="utf-8") as fh:
                items = json.load(fh)
        except (OSError, ValueError):
            return []
        if any("id" not in h for h in items):
            # Einträge aus Versionen vor 0.4.0 bekommen einmalig eine ID
            with _lock:
                for h in items:
                    h.setdefault("id", uuid.uuid4().hex[:12])
                self._write_json(self.history_file, items)
        return items

    def add_history(self, entry: dict):
        with _lock:
            items = self.history()
            items.insert(0, {"id": uuid.uuid4().hex[:12], "time": int(time.time()), **entry})
            self._write_json(self.history_file, items[:MAX_HISTORY])

    def delete_history(self, entry_id: str | None = None):
        """Einen Eintrag löschen, ohne ID den ganzen Verlauf."""
        with _lock:
            items = self.history()
            if entry_id is None:
                rest = []
            else:
                rest = [h for h in items if h.get("id") != entry_id]
                if len(rest) == len(items):
                    raise StorageError("Eintrag nicht gefunden")
            self._write_json(self.history_file, rest)
