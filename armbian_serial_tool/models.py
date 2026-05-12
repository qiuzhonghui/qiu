from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any, Optional


def _hex(value: Optional[int]) -> Optional[str]:
    if value is None:
        return None
    return f"{value:04x}"


def _stable_id(match_key: str) -> str:
    return hashlib.sha1(match_key.encode("utf-8")).hexdigest()[:16]


def build_match_key(
    path: str,
    serial_number: Optional[str],
    vid: Optional[str],
    pid: Optional[str],
    location: Optional[str],
) -> str:
    if serial_number and vid and pid:
        return f"usb:{vid}:{pid}:{serial_number}"
    if vid and pid and location:
        return f"usb:{vid}:{pid}:{location}"
    if vid and pid:
        return f"usb:{vid}:{pid}:{path}"
    return f"path:{path}"


@dataclass(slots=True)
class SerialConfig:
    baudrate: int = 115200
    bytesize: int = 8
    parity: str = "N"
    stopbits: float = 1
    xonxoff: bool = False
    rtscts: bool = False
    dsrdtr: bool = False
    timeout: float = 0.1

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> "SerialConfig":
        if not data:
            return cls()
        return cls(
            baudrate=int(data.get("baudrate", 115200)),
            bytesize=int(data.get("bytesize", 8)),
            parity=str(data.get("parity", "N")).upper(),
            stopbits=float(data.get("stopbits", 1)),
            xonxoff=bool(data.get("xonxoff", False)),
            rtscts=bool(data.get("rtscts", False)),
            dsrdtr=bool(data.get("dsrdtr", False)),
            timeout=float(data.get("timeout", 0.1)),
        ).normalized()

    def normalized(self) -> "SerialConfig":
        parity = self.parity.upper()
        if parity not in {"N", "E", "O", "M", "S"}:
            parity = "N"
        bytesize = self.bytesize if self.bytesize in {5, 6, 7, 8} else 8
        stopbits = self.stopbits if self.stopbits in {1, 1.5, 2} else 1
        return SerialConfig(
            baudrate=max(1, int(self.baudrate)),
            bytesize=bytesize,
            parity=parity,
            stopbits=stopbits,
            xonxoff=bool(self.xonxoff),
            rtscts=bool(self.rtscts),
            dsrdtr=bool(self.dsrdtr),
            timeout=max(0.0, float(self.timeout)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "baudrate": self.baudrate,
            "bytesize": self.bytesize,
            "parity": self.parity,
            "stopbits": self.stopbits,
            "xonxoff": self.xonxoff,
            "rtscts": self.rtscts,
            "dsrdtr": self.dsrdtr,
            "timeout": self.timeout,
        }

    def to_pyserial_kwargs(self) -> dict[str, Any]:
        import serial

        bytesize_map = {
            5: serial.FIVEBITS,
            6: serial.SIXBITS,
            7: serial.SEVENBITS,
            8: serial.EIGHTBITS,
        }
        parity_map = {
            "N": serial.PARITY_NONE,
            "E": serial.PARITY_EVEN,
            "O": serial.PARITY_ODD,
            "M": serial.PARITY_MARK,
            "S": serial.PARITY_SPACE,
        }
        stopbits_map = {
            1: serial.STOPBITS_ONE,
            1.5: serial.STOPBITS_ONE_POINT_FIVE,
            2: serial.STOPBITS_TWO,
        }
        return {
            "baudrate": self.baudrate,
            "bytesize": bytesize_map[self.bytesize],
            "parity": parity_map[self.parity],
            "stopbits": stopbits_map[self.stopbits],
            "xonxoff": self.xonxoff,
            "rtscts": self.rtscts,
            "dsrdtr": self.dsrdtr,
            "timeout": self.timeout,
        }


@dataclass(slots=True)
class SerialDevice:
    id: str
    match_key: str
    path: str
    description: str
    hwid: str
    manufacturer: Optional[str] = None
    product: Optional[str] = None
    serial_number: Optional[str] = None
    vid: Optional[str] = None
    pid: Optional[str] = None
    location: Optional[str] = None
    interface: Optional[str] = None

    @classmethod
    def from_port(cls, port: Any) -> "SerialDevice":
        vid = _hex(getattr(port, "vid", None))
        pid = _hex(getattr(port, "pid", None))
        serial_number = getattr(port, "serial_number", None)
        location = getattr(port, "location", None)
        path = getattr(port, "device")
        match_key = build_match_key(path, serial_number, vid, pid, location)
        return cls(
            id=_stable_id(match_key),
            match_key=match_key,
            path=path,
            description=getattr(port, "description", "") or path,
            hwid=getattr(port, "hwid", "") or "",
            manufacturer=getattr(port, "manufacturer", None),
            product=getattr(port, "product", None),
            serial_number=serial_number,
            vid=vid,
            pid=pid,
            location=location,
            interface=getattr(port, "interface", None),
        )

    @property
    def label(self) -> str:
        return self.product or self.description or self.path

    def fingerprint(self) -> tuple[Any, ...]:
        return (
            self.path,
            self.description,
            self.hwid,
            self.manufacturer,
            self.product,
            self.serial_number,
            self.vid,
            self.pid,
            self.location,
            self.interface,
        )
