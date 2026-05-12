from __future__ import annotations

from collections.abc import Callable
import threading
import time
from typing import Optional

from serial.tools import list_ports

from .models import SerialDevice


RegistryCallback = Callable[[list[SerialDevice], list[SerialDevice], list[SerialDevice]], None]


class DeviceRegistry:
    def __init__(self, on_change: Optional[RegistryCallback] = None, scan_interval: float = 1.0) -> None:
        self._on_change = on_change
        self._scan_interval = scan_interval
        self._devices: dict[str, SerialDevice] = {}
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self.refresh()
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="serial-device-registry", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self.refresh()
            self._stop_event.wait(self._scan_interval)

    def _scan(self) -> dict[str, SerialDevice]:
        scanned: dict[str, SerialDevice] = {}
        for port in list_ports.comports():
            device = SerialDevice.from_port(port)
            scanned[device.id] = device
        return scanned

    def refresh(self) -> None:
        try:
            scanned = self._scan()
        except Exception:
            return

        with self._lock:
            old_devices = self._devices
            old_keys = set(old_devices)
            new_keys = set(scanned)
            added = [scanned[key] for key in sorted(new_keys - old_keys)]
            removed = [old_devices[key] for key in sorted(old_keys - new_keys)]
            changed = [
                scanned[key]
                for key in sorted(new_keys & old_keys)
                if scanned[key].fingerprint() != old_devices[key].fingerprint()
            ]
            if added or removed or changed:
                self._devices = scanned
                callback = self._on_change
            elif old_devices:
                self._devices = scanned
                callback = None
            else:
                self._devices = scanned
                callback = None

        if callback:
            callback(added, removed, changed)

    def list_devices(self) -> list[SerialDevice]:
        with self._lock:
            return list(self._devices.values())

    def get(self, device_id: str) -> Optional[SerialDevice]:
        with self._lock:
            return self._devices.get(device_id)
