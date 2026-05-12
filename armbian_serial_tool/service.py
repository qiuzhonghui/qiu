from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import threading
from typing import Optional
import uuid

from .config_store import ConfigStore
from .models import SerialConfig, SerialDevice
from .registry import DeviceRegistry
from .sessions import SerialSession


class SerialToolService:
    def __init__(self, config_store: Optional[ConfigStore] = None, registry: Optional[DeviceRegistry] = None) -> None:
        self.config_store = config_store or ConfigStore()
        self.registry = registry or DeviceRegistry(on_change=self._handle_registry_change)
        self._events: deque[dict[str, str]] = deque(maxlen=50)
        self._busy_devices: dict[str, str] = {}
        self._sessions: dict[str, SerialSession] = {}
        self._session_owners: dict[str, str] = {}
        self._lock = threading.RLock()
        self._running = False
        self._push_event("服务已初始化", level="info")

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
        self.registry.start()
        self._push_event("开始检测 USB 串口设备", level="info")

    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
        session_ids = list(self._sessions)
        for session_id in session_ids:
            self.close_session(session_id)
        self.registry.stop()
        self._push_event("服务已停止", level="info")

    def _timestamp(self) -> str:
        return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")

    def _push_event(self, message: str, level: str = "info") -> None:
        with self._lock:
            self._events.appendleft({"time": self._timestamp(), "level": level, "message": message})

    def _handle_registry_change(
        self,
        added: list[SerialDevice],
        removed: list[SerialDevice],
        changed: list[SerialDevice],
    ) -> None:
        for device in added:
            self._push_event(f"检测到新设备: {device.path} ({device.label})")
        for device in removed:
            self._push_event(f"设备已移除: {device.path} ({device.label})", level="warning")
            owner = self._busy_devices.get(device.id)
            if owner:
                self._push_event(f"设备占用状态已释放: {device.path}", level="warning")
                self._busy_devices.pop(device.id, None)
        for device in changed:
            self._push_event(f"设备信息已更新: {device.path} ({device.label})")

    def get_recent_events(self, limit: int = 20) -> list[dict[str, str]]:
        with self._lock:
            return list(self._events)[:limit]

    def refresh_devices(self) -> None:
        self.registry.refresh()

    def _merge_device(self, device: SerialDevice) -> dict[str, object]:
        alias, config, has_saved = self.config_store.get_effective(device)
        connection_owner = self._busy_devices.get(device.id)
        display_name = alias or device.label
        return {
            "id": device.id,
            "path": device.path,
            "matchKey": device.match_key,
            "displayName": display_name,
            "alias": alias,
            "manufacturer": device.manufacturer,
            "product": device.product,
            "description": device.description,
            "serialNumber": device.serial_number,
            "vid": device.vid,
            "pid": device.pid,
            "location": device.location,
            "interface": device.interface,
            "hwid": device.hwid,
            "config": config.to_dict(),
            "hasSavedConfig": has_saved,
            "isConnected": connection_owner is not None,
            "connectionOwner": connection_owner,
            "label": device.label,
        }

    def list_devices(self) -> list[dict[str, object]]:
        devices = [self._merge_device(device) for device in self.registry.list_devices()]
        devices.sort(key=lambda item: (str(item.get("displayName", "")).lower(), str(item.get("path", "")).lower()))
        return devices

    def get_device(self, device_id: str) -> Optional[SerialDevice]:
        return self.registry.get(device_id)

    def get_device_view(self, device_id: str) -> Optional[dict[str, object]]:
        device = self.get_device(device_id)
        if device is None:
            return None
        return self._merge_device(device)

    def get_effective_config(self, device_id: str) -> SerialConfig:
        device = self.get_device(device_id)
        if device is None:
            raise KeyError(device_id)
        _, config, _ = self.config_store.get_effective(device)
        return config

    def save_device_config(self, device_id: str, alias: Optional[str], config: SerialConfig) -> dict[str, object]:
        device = self.get_device(device_id)
        if device is None:
            raise KeyError(device_id)
        stored_alias = alias.strip() if isinstance(alias, str) else None
        if stored_alias == "":
            stored_alias = None
        self.config_store.upsert(device, stored_alias, config)
        self._push_event(f"已保存配置: {device.path} ({stored_alias or device.label})")
        return self._merge_device(device)

    def claim_device(self, device_id: str, owner: str) -> bool:
        with self._lock:
            current_owner = self._busy_devices.get(device_id)
            if current_owner and current_owner != owner:
                return False
            self._busy_devices[device_id] = owner
            return True

    def release_device(self, device_id: str, owner: str) -> None:
        with self._lock:
            current_owner = self._busy_devices.get(device_id)
            if current_owner == owner:
                self._busy_devices.pop(device_id, None)

    def create_web_session(self, device_id: str) -> str:
        device = self.get_device(device_id)
        if device is None:
            raise KeyError(device_id)
        owner = f"web:{uuid.uuid4().hex[:8]}"
        if not self.claim_device(device_id, owner):
            raise RuntimeError("设备当前正被其他会话占用")
        config = self.get_effective_config(device_id)
        try:
            session = SerialSession(device, config, owner)
            session.start()
        except Exception:
            self.release_device(device_id, owner)
            raise

        session_id = uuid.uuid4().hex
        with self._lock:
            self._sessions[session_id] = session
            self._session_owners[session_id] = owner
        self._push_event(f"已建立 Web 串口会话: {device.path}")
        return session_id

    def get_session(self, session_id: str) -> Optional[SerialSession]:
        with self._lock:
            return self._sessions.get(session_id)

    def close_session(self, session_id: str) -> None:
        with self._lock:
            session = self._sessions.pop(session_id, None)
            owner = self._session_owners.pop(session_id, None)
        if session is None:
            return
        try:
            session.close()
        finally:
            if owner:
                self.release_device(session.device.id, owner)
            self._push_event(f"已断开会话: {session.device.path}")
