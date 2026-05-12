from pathlib import Path

from armbian_serial_tool.config_store import ConfigStore
from armbian_serial_tool.models import SerialConfig, SerialDevice


def build_device(path: str = "/dev/ttyUSB0") -> SerialDevice:
    return SerialDevice(
        id="device-1",
        match_key="usb:1a86:7523:abc123",
        path=path,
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


def test_config_store_round_trip(tmp_path: Path) -> None:
    store = ConfigStore(str(tmp_path / "config.json"))
    device = build_device()
    config = SerialConfig(baudrate=9600, bytesize=7, parity="E", stopbits=2)

    store.upsert(device, "调试口", config)

    loaded_alias, loaded_config, has_saved = store.get_effective(device)

    assert has_saved is True
    assert loaded_alias == "调试口"
    assert loaded_config.baudrate == 9600
    assert loaded_config.bytesize == 7
    assert loaded_config.parity == "E"
    assert loaded_config.stopbits == 2
