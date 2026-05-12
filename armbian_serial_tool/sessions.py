from __future__ import annotations

import queue
import threading
from typing import Optional

import serial

from .models import SerialConfig, SerialDevice


class SerialSession:
    def __init__(self, device: SerialDevice, config: SerialConfig, owner: str) -> None:
        self.device = device
        self.config = config.normalized()
        self.owner = owner
        self._serial = serial.Serial(device.path, **self.config.to_pyserial_kwargs())
        self._output_queue: queue.Queue[str] = queue.Queue()
        self._stop_event = threading.Event()
        self._reader_thread = threading.Thread(target=self._reader_loop, name=f"serial-session-{device.id}", daemon=True)

    def start(self) -> None:
        self._reader_thread.start()

    def _reader_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                chunk = self._serial.read(self._serial.in_waiting or 1)
            except serial.SerialException:
                self._output_queue.put("\r\n[串口连接已断开]\r\n")
                self._stop_event.set()
                break
            if chunk:
                self._output_queue.put(chunk.decode("utf-8", errors="replace"))

    def write_text(self, text: str) -> None:
        if not text:
            return
        self._serial.write(text.encode("utf-8", errors="replace"))

    def drain_output(self, limit: int = 128) -> list[str]:
        output: list[str] = []
        for _ in range(limit):
            try:
                output.append(self._output_queue.get_nowait())
            except queue.Empty:
                break
        return output

    def close(self) -> None:
        self._stop_event.set()
        if self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1)
        if self._serial.is_open:
            self._serial.close()

    @property
    def is_alive(self) -> bool:
        return not self._stop_event.is_set() and self._serial.is_open
