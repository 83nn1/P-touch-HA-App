"""Drucker vor dem Druck einschalten und nach Leerlauf wieder ausschalten.

Der PT-P700 schaltet sich nach einer Weile ohne Benutzung selbst aus und ist dann
am USB verschwunden. Einschalten per USB-Befehl geht nicht (die Taste ist rein
mechanisch). Lösung: eine schaltbare Steckdose (oder jede andere Entität, die
homeassistant.turn_on kennt) vor dem Netzteil. Vor dem Druck wird sie
eingeschaltet und gewartet, bis der Drucker am USB antwortet.

Voraussetzung: Der Drucker muss beim Anlegen von Netzstrom von selbst
starten. Falls er das nicht tut, meldet ensure_on das verständlich.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from typing import Callable

from .printer import PrinterNotFound

log = logging.getLogger("ptouch.power")


def ha_service_caller(token: str | None, base: str = "http://supervisor/core/api"):
    """Ruft homeassistant.turn_on/turn_off über die Supervisor-API auf."""

    def call(action: str, entity_id: str):
        if not token:
            raise PrinterNotFound("Kein Zugriff auf Home Assistant (homeassistant_api fehlt)")
        req = urllib.request.Request(
            f"{base}/services/homeassistant/{action}",
            data=json.dumps({"entity_id": entity_id}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST")
        try:
            urllib.request.urlopen(req, timeout=15).close()
        except Exception as err:  # noqa: BLE001
            raise PrinterNotFound(f"{entity_id} konnte nicht geschaltet werden: {err}") from err
        log.info("%s: %s", entity_id, action)

    return call


class PowerManager:
    def __init__(self, entity: str | None, call_service: Callable[[str, str], None],
                 probe: Callable[[], dict], on_timeout: float = 30, idle_off_s: float = 0,
                 poll_s: float = 1.5):
        self.entity = (entity or "").strip() or None
        self.call_service = call_service
        self.probe = probe
        self.on_timeout = on_timeout
        self.idle_off_s = idle_off_s
        self.poll_s = poll_s
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    @property
    def configured(self) -> bool:
        return self.entity is not None

    def ensure_on(self) -> dict:
        """Drucker erreichbar machen. Gibt den Status zurück oder wirft PrinterNotFound."""
        with self._lock:
            try:
                return self.probe()
            except PrinterNotFound:
                if not self.configured:
                    raise
            log.info("Drucker aus – schalte %s ein", self.entity)
            self.call_service("turn_on", self.entity)
            deadline = time.monotonic() + self.on_timeout
            while time.monotonic() < deadline:
                time.sleep(self.poll_s)
                try:
                    status = self.probe()
                    log.info("Drucker nach Einschalten erreichbar")
                    self.touch()
                    return status
                except PrinterNotFound:
                    continue
            raise PrinterNotFound(
                f"{self.entity} ist an, aber der Drucker meldet sich nach {self.on_timeout:g} s nicht am USB. "
                "Startet der P-touch nicht von selbst, wenn er Strom bekommt, hilft die Steckdose nicht – "
                "dann Auto-Aus im Drucker abschalten (Doku: „Drucker schaltet sich von selbst aus“). "
                "Der PT-P700 startet bei Strom-an nicht von selbst.")

    def turn_on(self):
        if not self.configured:
            raise PrinterNotFound("Keine Steckdose für den Drucker eingerichtet (Option power_switch)")
        return self.ensure_on()

    def turn_off(self):
        if self.configured:
            self.call_service("turn_off", self.entity)

    def touch(self):
        """Nach Benutzung aufrufen: startet den Leerlauf-Timer für das Ausschalten neu."""
        if not (self.configured and self.idle_off_s > 0):
            return
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(self.idle_off_s, self._idle_off)
        self._timer.daemon = True
        self._timer.start()

    def _idle_off(self):
        try:
            log.info("Leerlauf – schalte %s aus", self.entity)
            self.turn_off()
        except PrinterNotFound as err:
            log.warning("%s", err)
