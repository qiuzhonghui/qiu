from pathlib import Path

from fastapi.testclient import TestClient

from armbian_serial_tool.config_store import ConfigStore
from armbian_serial_tool.models import SerialDevice
from armbian_serial_tool.service import SerialToolService
from armbian_serial_tool.web import create_app


class DummyRegistry:
    def __init__(self) -> None:
        self.devices = {
            "device-1": SerialDevice(
                id="device-1",
                match_key="usb:1a86:7523:abc123",
                path="/dev/ttyUSB0",
                description="USB Serial",
                hwid="USB VID:PID=1A86:7523",
                manufacturer="QinHeng",
                product="USB2.0-Serial",
                serial_number="abc123",
                vid="1a86",
                pid="7523",
                location="1-1.2",
                interface=None,
            )
        }

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def refresh(self) -> None:
        return None

    def list_devices(self):
        return list(self.devices.values())

    def get(self, device_id: str):
        return self.devices.get(device_id)


def test_api_updates_config(tmp_path: Path) -> None:
    service = SerialToolService(config_store=ConfigStore(str(tmp_path / "config.json")), registry=DummyRegistry())
    app = create_app(service)
    client = TestClient(app)

    response = client.post(
        "/api/devices/device-1/config",
        json={
            "alias": "主串口",
            "config": {
                "baudrate": 57600,
                "bytesize": 8,
                "parity": "N",
                "stopbits": 1,
                "xonxoff": False,
                "rtscts": False,
                "dsrdtr": False,
                "timeout": 0.2,
            },
        },
    )
    assert response.status_code == 200

    devices = client.get("/api/devices").json()["devices"]
    assert devices[0]["alias"] == "主串口"
    assert devices[0]["config"]["baudrate"] == 57600
