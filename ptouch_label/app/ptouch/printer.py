"""USB-Anbindung an den Drucker (pyusb/libusb) und ein Trockenlauf-Drucker."""

from __future__ import annotations

import logging
import os
import threading
import time

from . import protocol as P

log = logging.getLogger("ptouch.printer")

EP_OUT = 0x02
EP_IN = 0x81
WRITE_TIMEOUT_MS = 15000
CHUNK = 64 * 64


class PrinterError(RuntimeError):
    """Drucker nicht erreichbar oder meldet einen Fehler."""


class PrinterNotFound(PrinterError):
    """Kein Drucker am USB – typischerweise ausgeschaltet (Auto-Aus)."""


class UsbPrinter:
    """Spricht direkt mit dem ersten gefundenen unterstützten Brother-Drucker."""

    def __init__(self):
        self.lock = threading.Lock()

    # -- Gerätesuche ------------------------------------------------------- #
    @staticmethod
    def _usb():
        try:
            import usb.core  # noqa: PLC0415
            import usb.util  # noqa: PLC0415
        except ImportError as err:  # pragma: no cover
            raise PrinterError("pyusb ist nicht installiert") from err
        return usb

    def find(self):
        usb = self._usb()
        try:
            devices = list(usb.core.find(find_all=True, idVendor=P.VENDOR_BROTHER))
        except usb.core.NoBackendError as err:
            raise PrinterError("libusb nicht gefunden") from err
        for dev in devices:
            if dev.idProduct in P.SUPPORTED_MODELS:
                return dev
        for dev in devices:
            if dev.idProduct in P.KNOWN_UNUSABLE:
                raise PrinterError(P.KNOWN_UNUSABLE[dev.idProduct])
        if devices:
            ids = ", ".join(f"{d.idVendor:04x}:{d.idProduct:04x}" for d in devices)
            raise PrinterError(f"Brother-Gerät gefunden, aber nicht unterstützt ({ids})")
        raise PrinterNotFound("Kein P-touch gefunden. Drucker ausgeschaltet? USB-Kabel und Strom prüfen.")

    def _open(self):
        usb = self._usb()
        dev = self.find()
        try:
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
        except (NotImplementedError, usb.core.USBError):
            pass
        try:
            dev.set_configuration()
        except usb.core.USBError as err:
            # Bereits konfiguriert (z. B. nach vorherigem Auftrag) ist kein Fehler
            if getattr(err, "errno", None) != 16:
                log.debug("set_configuration: %s", err)
        return dev

    def _close(self, dev):
        try:
            self._usb().util.dispose_resources(dev)
        except Exception:  # noqa: BLE001
            pass

    # -- Low-Level ----------------------------------------------------------- #
    def _write(self, dev, data: bytes):
        for i in range(0, len(data), CHUNK):
            dev.write(EP_OUT, data[i:i + CHUNK], WRITE_TIMEOUT_MS)

    def _read_status(self, dev, timeout_s: float) -> P.Status | None:
        usb = self._usb()
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                data = bytes(dev.read(EP_IN, 64, 500))
            except usb.core.USBTimeoutError:
                continue
            except usb.core.USBError as err:
                if getattr(err, "errno", None) == 110:  # Timeout bei älterem pyusb
                    continue
                raise PrinterError(f"USB-Lesefehler: {err}") from err
            if len(data) >= P.STATUS_LEN:
                return P.Status.parse(data[:P.STATUS_LEN])
            time.sleep(0.05)
        return None

    def _query(self, dev) -> P.Status:
        self._write(dev, P.INVALIDATE + P.INITIALIZE)
        for _ in range(3):
            self._write(dev, P.STATUS_REQUEST)
            status = self._read_status(dev, 2.0)
            if status:
                return status
        raise PrinterError("Drucker antwortet nicht auf die Statusabfrage")

    # -- API ----------------------------------------------------------------- #
    def info(self) -> dict:
        with self.lock:
            dev = self._open()
            try:
                status = self._query(dev)
                name = P.SUPPORTED_MODELS[dev.idProduct][0]
                result = status.to_dict()
                result.update(model=name, usb_id=f"{dev.idVendor:04x}:{dev.idProduct:04x}")
                return result
            finally:
                self._close(dev)

    def print_job(self, job: bytes, pages: int, expected_tape: int | None = None,
                  length_mm: float = 0) -> dict:
        with self.lock:
            dev = self._open()
            try:
                status = self._query(dev)
                if status.errors:
                    raise PrinterError(", ".join(status.errors))
                if expected_tape and status.tape_mm != expected_tape:
                    raise PrinterError(
                        f"Eingelegt ist {status.tape_mm} mm Band, das Etikett ist für {expected_tape} mm")
                needs_reply = P.SUPPORTED_MODELS[dev.idProduct][2]
                head, body = P.split_job_header(job)
                if needs_reply and head:
                    # Der P700 schickt nach der Umschaltung in den Rastermodus einen Status.
                    self._write(dev, head)
                    self._read_status(dev, 1.0)
                    self._write(dev, body)
                else:
                    self._write(dev, job)
                done = 0
                # ca. 20 mm/s plus Reserve; lange Streifen brauchen entsprechend länger
                deadline = time.monotonic() + 30 + 15 * pages + length_mm / 20
                while done < pages and time.monotonic() < deadline:
                    st = self._read_status(dev, 2.0)
                    if st is None:
                        continue
                    if st.status_type == 0x02 or st.errors:
                        raise PrinterError("Druckerfehler: " + (", ".join(st.errors) or "unbekannt"))
                    if st.status_type == 0x01:
                        done += 1
                if done < pages:
                    raise PrinterError(f"Keine Fertigmeldung vom Drucker ({done}/{pages} Etiketten)")
                return {"printed": done, "tape_mm": status.tape_mm}
            finally:
                self._close(dev)


class DryRunPrinter:
    """Druckt nicht, sondern legt die Auftragsdaten ab. Für Entwicklung und Tests."""

    def __init__(self, tape_mm: int = 12, out_dir: str = "/tmp/ptouch-dryrun"):
        self.tape_mm = tape_mm
        self.out_dir = out_dir
        self.lock = threading.Lock()
        self.last_job: bytes | None = None
        self.powered = True  # für Tests der Einschalt-Automatik

    def info(self) -> dict:
        if not self.powered:
            raise PrinterNotFound("Kein P-touch gefunden (Trockenlauf: ausgeschaltet)")
        result = P.Status.parse(P.fake_status(self.tape_mm)).to_dict()
        result.update(model="Trockenlauf (kein Drucker)", usb_id="-", dry_run=True)
        return result

    def print_job(self, job: bytes, pages: int, expected_tape: int | None = None,
                  length_mm: float = 0) -> dict:
        with self.lock:
            if not self.powered:
                raise PrinterNotFound("Kein P-touch gefunden (Trockenlauf: ausgeschaltet)")
            if expected_tape and expected_tape != self.tape_mm:
                raise PrinterError(
                    f"Eingelegt ist {self.tape_mm} mm Band, das Etikett ist für {expected_tape} mm")
            self.last_job = job
            os.makedirs(self.out_dir, exist_ok=True)
            path = os.path.join(self.out_dir, f"job-{int(time.time() * 1000)}.bin")
            with open(path, "wb") as fh:
                fh.write(job)
            log.info("Trockenlauf: %d Etikett(en), %d Bytes -> %s", pages, len(job), path)
            return {"printed": pages, "tape_mm": self.tape_mm, "dry_run": True}
