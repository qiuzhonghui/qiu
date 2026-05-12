from __future__ import annotations

from pathlib import Path
import json
import os
import threading
from typing import Any, Optional

from .models import SerialConfig, SerialDevice


class ConfigStore:
    def __init__(self, config_path: Optional[str] = None) -> None:
        default_path = Path.home() / ".config" / "armbian-serial-tool" / "config.json"
        self.path = Path(config_path or os.getenv("SERIAL_TOOL_CONFIG_PATH") or default_path)
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {"version": 1, "devices": []}
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.path.exists():
                return
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._data = {"version": 1, "devices": []}
            self._data.setdefault("version", 1)
            self._data.setdefault("devices", [])

    def _save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self.path.with_suffix(".tmp")
            temp_path.write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temp_path.replace(self.path)

    def _score_entry(self, entry: dict[str, Any], device: SerialDevice) -> int:
        if entry.get("match_key") == device.match_key:
            return 100
        if entry.get("serial_number") and device.serial_number and entry.get("serial_number") == device.serial_number:
            return 90
        if (
            entry.get("vid")
            and entry.get("pid")
            and entry.get("location")
            and entry.get("vid") == device.vid
            and entry.get("pid") == device.pid
            and entry.get("location") == device.location
        ):
            return 80
        if entry.get("vid") and entry.get("pid") and entry.get("vid") == device.vid and entry.get("pid") == device.pid:
            return 60
        if entry.get("last_path") == device.path:
            return 30
        return 0

    def _find_best_entry(self, device: SerialDevice) -> Optional[dict[str, Any]]:
        best_entry: Optional[dict[str, Any]] = None
        best_score = 0
        for entry in self._data.get("devices", []):
            score = self._score_entry(entry, device)
            if score > best_score:
                best_score = score
                best_entry = entry
        return best_entry

    def get_effective(self, device: SerialDevice) -> tuple[Optional[str], SerialConfig, bool]:
        with self._lock:
            entry = self._find_best_entry(device)
            if not entry:
                return None, SerialConfig(), False
            return entry.get("alias") or None, SerialConfig.from_dict(entry.get("config")), True

    def upsert(self, device: SerialDevice, alias: Optional[str], config: SerialConfig) -> dict[str, Any]:
        with self._lock:
            entry = self._find_best_entry(device)
            if entry is None:
                entry = {}
                self._data.setdefault("devices", []).append(entry)
            entry.update(
                {
                    "match_key": device.match_key,
                    "serial_number": device.serial_number,
                    "vid": device.vid,
                    "pid": device.pid,
                    "location": device.location,
                    "last_path": device.path,
                    "alias": alias or None,
                    "config": config.normalized().to_dict(),
                }
            )
            self._save()
            return entry

    def list_entries(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._data.get("devices", []))
