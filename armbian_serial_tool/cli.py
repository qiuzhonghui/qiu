from __future__ import annotations

from dataclasses import dataclass
import os
import select
import sys
import termios
import tty
from typing import Optional
import uuid

from prompt_toolkit import PromptSession
from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
import serial

from .models import SerialConfig
from .service import SerialToolService

EXIT_BYTE = b""


@dataclass
class MenuAction:
    action: str
    device_id: Optional[str] = None


class DeviceMenu:
    def __init__(self, service: SerialToolService) -> None:
        self.service = service
        self.selected_index = 0
        self.control = FormattedTextControl(text=self._render)
        self.app = Application(
            layout=Layout(Window(content=self.control, always_hide_cursor=True)),
            key_bindings=self._bindings(),
            full_screen=True,
            refresh_interval=1.0,
        )

    def _bindings(self) -> KeyBindings:
        bindings = KeyBindings()

        @bindings.add("up")
        def _up(event) -> None:
            devices = self.service.list_devices()
            if devices:
                self.selected_index = max(0, self.selected_index - 1)
                event.app.invalidate()

        @bindings.add("down")
        def _down(event) -> None:
            devices = self.service.list_devices()
            if devices:
                self.selected_index = min(len(devices) - 1, self.selected_index + 1)
                event.app.invalidate()

        @bindings.add("r")
        def _refresh(event) -> None:
            self.service.refresh_devices()
            event.app.invalidate()

        @bindings.add("enter")
        def _connect(event) -> None:
            device_id = self._current_device_id()
            if device_id:
                event.app.exit(result=MenuAction("connect", device_id))

        @bindings.add("a")
        def _alias(event) -> None:
            device_id = self._current_device_id()
            if device_id:
                event.app.exit(result=MenuAction("alias", device_id))

        @bindings.add("c")
        def _config(event) -> None:
            device_id = self._current_device_id()
            if device_id:
                event.app.exit(result=MenuAction("config", device_id))

        @bindings.add("q")
        @bindings.add("c-c")
        def _quit(event) -> None:
            event.app.exit(result=MenuAction("quit"))

        return bindings

    def _current_device_id(self) -> Optional[str]:
        devices = self.service.list_devices()
        if not devices:
            return None
        self.selected_index = max(0, min(self.selected_index, len(devices) - 1))
        return str(devices[self.selected_index]["id"])

    def _render(self):
        devices = self.service.list_devices()
        events = self.service.get_recent_events(limit=6)
        if devices:
            self.selected_index = max(0, min(self.selected_index, len(devices) - 1))
        else:
            self.selected_index = 0

        lines: list[tuple[str, str]] = []
        lines.append(("class:title", "Armbian USB 串口工具\n"))
        lines.append(("class:hint", "按键: ↑/↓ 选择  Enter 连接  a 改别名  c 改参数  r 刷新  q 退出\n\n"))

        if not devices:
            lines.append(("class:warning", "当前未检测到可用串口设备，工具会自动持续扫描。\n\n"))
        else:
            for index, device in enumerate(devices):
                prefix = "▶" if index == self.selected_index else " "
                status = "占用中" if device["isConnected"] else "空闲"
                saved = "已加载保存配置" if device["hasSavedConfig"] else "使用默认配置"
                alias = device["alias"] or "-"
                cfg = device["config"]
                lines.append(("class:selected" if index == self.selected_index else "", f"{prefix} [{index + 1}] {device['displayName']}  {device['path']}  [{status}]\n"))
                lines.append(("", f"    别名: {alias} | {saved} | 波特率 {cfg['baudrate']} | {cfg['bytesize']}{cfg['parity']}{cfg['stopbits']}\n"))
                lines.append(("", f"    VID: {device['vid'] or '-'} | PID: {device['pid'] or '-'} | 序列号: {device['serialNumber'] or '-'}\n\n"))

        lines.append(("class:title", "最近事件\n"))
        if not events:
            lines.append(("", "暂无事件\n"))
        else:
            for event in events:
                lines.append(("", f"- {event['time']}  {event['message']}\n"))

        return lines

    def run(self) -> MenuAction:
        return self.app.run()


def _pause(message: str = "按回车继续...") -> None:
    input(message)


def _prompt_text(session: PromptSession[str], title: str, current_value: str, allow_clear: bool = False) -> Optional[str]:
    print(title)
    if allow_clear:
        print("直接回车保留当前值，输入 - 清空。")
    else:
        print("直接回车保留当前值。")
    value = session.prompt(f"当前值 [{current_value}]: ").strip()
    if value == "":
        return current_value
    if allow_clear and value == "-":
        return None
    return value


def _prompt_int(session: PromptSession[str], title: str, current_value: int, allowed: Optional[set[int]] = None) -> int:
    while True:
        raw = session.prompt(f"{title} [{current_value}]: ").strip()
        if not raw:
            return current_value
        try:
            value = int(raw)
        except ValueError:
            print("请输入整数。")
            continue
        if allowed and value not in allowed:
            print(f"仅支持: {sorted(allowed)}")
            continue
        return value


def _prompt_float(session: PromptSession[str], title: str, current_value: float, allowed: Optional[set[float]] = None) -> float:
    while True:
        raw = session.prompt(f"{title} [{current_value}]: ").strip()
        if not raw:
            return current_value
        try:
            value = float(raw)
        except ValueError:
            print("请输入数字。")
            continue
        if allowed and value not in allowed:
            print(f"仅支持: {sorted(allowed)}")
            continue
        return value


def _prompt_choice(session: PromptSession[str], title: str, current_value: str, allowed: set[str]) -> str:
    normalized_allowed = {item.upper() for item in allowed}
    while True:
        raw = session.prompt(f"{title} [{current_value}]: ").strip().upper()
        if not raw:
            return current_value
        if raw not in normalized_allowed:
            print(f"仅支持: {sorted(normalized_allowed)}")
            continue
        return raw


def _prompt_bool(session: PromptSession[str], title: str, current_value: bool) -> bool:
    while True:
        current = "y" if current_value else "n"
        raw = session.prompt(f"{title} [y/n, 当前 {current}]: ").strip().lower()
        if not raw:
            return current_value
        if raw in {"y", "yes", "1", "true"}:
            return True
        if raw in {"n", "no", "0", "false"}:
            return False
        print("请输入 y 或 n。")


def edit_alias(service: SerialToolService, prompt: PromptSession[str], device_id: str) -> None:
    device = service.get_device_view(device_id)
    if device is None:
        print("设备不存在。")
        _pause()
        return
    alias = _prompt_text(prompt, f"修改设备别名: {device['path']}", device.get("alias") or "", allow_clear=True)
    config = SerialConfig.from_dict(device["config"])
    service.save_device_config(device_id, alias, config)
    _pause("别名已保存，按回车返回菜单...")


def edit_config(service: SerialToolService, prompt: PromptSession[str], device_id: str) -> None:
    device = service.get_device_view(device_id)
    if device is None:
        print("设备不存在。")
        _pause()
        return
    config = SerialConfig.from_dict(device["config"])
    print(f"正在修改串口参数: {device['displayName']} ({device['path']})")
    updated = SerialConfig(
        baudrate=_prompt_int(prompt, "波特率", config.baudrate),
        bytesize=_prompt_int(prompt, "数据位", config.bytesize, {5, 6, 7, 8}),
        parity=_prompt_choice(prompt, "校验位", config.parity, {"N", "E", "O", "M", "S"}),
        stopbits=_prompt_float(prompt, "停止位", config.stopbits, {1.0, 1.5, 2.0}),
        xonxoff=_prompt_bool(prompt, "软件流控 xonxoff", config.xonxoff),
        rtscts=_prompt_bool(prompt, "硬件流控 rtscts", config.rtscts),
        dsrdtr=_prompt_bool(prompt, "硬件流控 dsrdtr", config.dsrdtr),
        timeout=_prompt_float(prompt, "读取超时秒数", config.timeout),
    )
    service.save_device_config(device_id, device.get("alias"), updated)
    _pause("参数已保存，按回车返回菜单...")


def connect_terminal(service: SerialToolService, device_id: str) -> None:
    device = service.get_device_view(device_id)
    if device is None:
        print("设备不存在。")
        _pause()
        return

    owner = f"cli:{uuid.uuid4().hex[:8]}"
    if not service.claim_device(device_id, owner):
        print("该设备当前正被其他会话占用。")
        _pause()
        return

    config = SerialConfig.from_dict(device["config"])
    try:
        ser = serial.Serial(device["path"], **config.to_pyserial_kwargs())
    except Exception as exc:
        service.release_device(device_id, owner)
        print(f"打开串口失败: {exc}")
        _pause()
        return

    print(f"已连接 {device['displayName']} ({device['path']})")
    print("按 Ctrl+] 退出串口会话。\n")

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    tty.setraw(fd)

    try:
        while True:
            readable, _, _ = select.select([fd], [], [], 0.05)
            if readable:
                data = os.read(fd, 1024)
                if EXIT_BYTE in data:
                    exit_index = data.index(EXIT_BYTE)
                    if exit_index > 0:
                        ser.write(data[:exit_index])
                    break
                if data:
                    ser.write(data)
            incoming = ser.read(ser.in_waiting or 1)
            if incoming:
                os.write(sys.stdout.fileno(), incoming)
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        ser.close()
        service.release_device(device_id, owner)
        print("\n\n串口会话已结束。")
        _pause()


def run_cli(service: Optional[SerialToolService] = None) -> int:
    serial_service = service or SerialToolService()
    serial_service.start()
    prompt = PromptSession[str]()
    try:
        while True:
            action = DeviceMenu(serial_service).run()
            if action.action == "quit":
                break
            if action.device_id is None:
                continue
            if action.action == "alias":
                edit_alias(serial_service, prompt, action.device_id)
            elif action.action == "config":
                edit_config(serial_service, prompt, action.device_id)
            elif action.action == "connect":
                connect_terminal(serial_service, action.device_id)
    finally:
        serial_service.stop()
    return 0
