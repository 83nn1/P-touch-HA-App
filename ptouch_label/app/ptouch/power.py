"""Drucker vor dem Druck einschalten und nach Leerlauf wieder ausschalten.

Der PT-P700 schaltet sich nach einer Weile ohne Benutzung selbst aus und ist dann
am USB verschwunden. Einschalten per USB-Befehl geht nicht (die Taste ist rein
mechanisch). Lösung: eine schaltbare Steckdose (oder jede andere Entität, die
homeassistant.turn_on kennt) vor dem Netzteil. Vor dem Druck wird sie
eingeschaltet und gewartet, bis der Drucker am USB antwortet.

Voraussetzung: Der Drucker muss beim Anlegen von Netzstrom von selbst
starten (PT-P700: im Brother Printer Setting Tool einstellbar). Ist die
Steckdose schon an und der Drucker trotzdem aus (Auto-Aus), wird sie kurz
aus- und wieder eingeschaltet.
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


def ha_state_getter(token: str | None, base: str = "http://supervisor/core/api"):
    """Liest den Zustand einer Entität ("on"/"off"/…); None, wenn nicht lesbar."""

    def get(entity_id: str):
        if not token:
            return None
        req = urllib.request.Request(f"{base}/states/{entity_id}",
                                     headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.load(resp).get("state")
        except Exception as err:  # noqa: BLE001
            log.debug("Zustand von %s nicht lesbar: %s", entity_id, err)
            return None

    return get


class PowerManager:
    def __init__(self, entity: str | None, call_service: Callable[[str, str], None],
                 probe: Callable[[], dict], on_timeout: float = 30, idle_off_s: float = 0,
                 poll_s: float = 1.5, get_state: Callable[[str], str | None] | None = None,
                 cycle_off_s: float = 3):
        self.entity = (entity or "").strip() or None
        self.call_service = call_service
        self.probe = probe
        self.on_timeout = on_timeout
        self.idle_off_s = idle_off_s
        self.poll_s = poll_s
        self.get_state = get_state
        self.cycle_off_s = cycle_off_s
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
            cycled = False
            if self.get_state and self.get_state(self.entity) == "on":
                # Steckdose ist an, Drucker trotzdem aus (Auto-Aus): Strom kurz weg, damit er neu startet
                self._cycle()
                cycled = True
            else:
                self.call_service("turn_on", self.entity)
            start = time.monotonic()
            deadline = start + self.on_timeout
            while time.monotonic() < deadline:
                time.sleep(self.poll_s)
                try:
                    status = self.probe()
                    log.info("Drucker nach Einschalten erreichbar")
                    self.touch()
                    return status
                except PrinterNotFound:
                    pass
                if not cycled and time.monotonic() - start > self.on_timeout / 2:
                    self._cycle()
                    cycled = True
            raise PrinterNotFound(
                f"{self.entity} ist an, aber der Drucker meldet sich nach {self.on_timeout:g} s nicht am USB. "
                "Ist im Printer Setting Tool das automatische Einschalten bei Netzanschluss aktiv? "
                "(Doku: „Drucker schaltet sich von selbst aus“)")

    def _cycle(self):
        log.info("Schalte %s kurz aus und wieder ein", self.entity)
        self.call_service("turn_off", self.entity)
        time.sleep(self.cycle_off_s)
        self.call_service("turn_on", self.entity)

    def turn_on(self):
        if not self.configured:
            raise PrinterNotFound("Keine Steckdose für den Drucker eingerichtet (Option power_switch)")
        return self.ensure_on()

    def turn_off(self):
        if self.configured:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            self.call_service("turn_off", self.entity)

    def state(self) -> str | None:
        """Zustand der Steckdose aus HA ("on"/"off"/"unavailable" …), None ohne Steckdose."""
        if not (self.configured and self.get_state):
            return None
        return self.get_state(self.entity)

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
