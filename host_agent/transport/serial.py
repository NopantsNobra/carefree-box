"""Explicit-port USB CDC runner. No auto-selection of unrelated serial devices."""
from __future__ import annotations
from typing import Callable
from .base import Transport, TransportError

class SerialTransport(Transport):
    def __init__(self, port: str, *, factory=None):
        self.port = port
        self._factory = factory
        self._serial = None
        self._callbacks: list[Callable[[str, str], None]] = []

    @property
    def connected(self):
        return self._serial is not None and bool(self._serial.is_open)

    def on_event(self, callback):
        self._callbacks.append(callback)

    def _emit(self, event, detail):
        for cb in list(self._callbacks):
            cb(event, detail)

    def connect(self):
        if self.connected:
            return
        try:
            factory = self._factory
            if factory is None:
                import serial
                factory = serial.Serial
            self._serial = factory(port=self.port, baudrate=115200, timeout=0, write_timeout=0.5)
        except Exception as exc:
            self._serial = None
            self._emit("error", str(exc))
            raise TransportError("serial open failed") from exc
        self._emit("connected", self.port)

    def disconnect(self):
        serial, self._serial = self._serial, None
        if serial is not None:
            try:
                serial.close()
            finally:
                self._emit("disconnected", self.port)

    def _fail(self, exc):
        self._emit("error", str(exc))
        self.disconnect()

    def read(self, max_bytes=65536):
        if not self.connected:
            return b""
        try:
            return self._serial.read(min(max_bytes, self._serial.in_waiting))
        except Exception as exc:
            self._fail(exc)
            return b""

    def write(self, data):
        if not self.connected:
            raise TransportError("serial disconnected")
        try:
            count = self._serial.write(data)
            if count != len(data):
                raise TransportError("partial serial write")
            return count
        except Exception as exc:
            self._fail(exc)
            raise TransportError("serial write failed; delivery unknown") from exc
