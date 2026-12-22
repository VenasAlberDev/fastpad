"""Protocolo de transporte entre `BluetoothService` e a pilha Bluetooth do sistema (1.1.0).

Isola completamente o `BluetoothService` de tipos e objetos do `python3-dbus`, permitindo que
testes de serviço e de interface gráfica rodem sobre um `FakeBluetoothTransport` em memória sem
tocar no D-Bus ou no rádio Bluetooth real da máquina.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from .rules import PairingRequest


@dataclass(frozen=True)
class RawAdapterState:
    path: str
    address: str
    name: str
    powered: bool
    discovering: bool


@dataclass(frozen=True)
class RawDeviceState:
    path: str
    adapter_path: str
    address: str
    name: str = ""
    alias: str = ""
    icon: str = ""
    device_class: int | None = None
    appearance: int | None = None
    uuids: tuple[str, ...] = ()
    paired: bool = False
    trusted: bool = False
    connected: bool = False
    rssi: int | None = None
    battery_percent: int | None = None


@dataclass(frozen=True)
class TransportError(Exception):
    error_name: str
    message: str = ""

    def __str__(self) -> str:
        return f"{self.error_name}: {self.message}" if self.message else self.error_name


ReplyCallback = Callable[[], None]
ErrorCallback = Callable[[TransportError], None]


class BluetoothTransport(Protocol):
    """Contrato assíncrono do transporte Bluetooth consumido pelo `BluetoothService`."""

    def start(
        self,
        *,
        on_state_changed: Callable[[], None],
        on_pairing_request: Callable[[PairingRequest | None], None],
        is_user_initiated: Callable[[str], bool],
    ) -> None: ...

    def close(self) -> None: ...

    def get_state(self) -> tuple[RawAdapterState | None, tuple[RawDeviceState, ...]]: ...

    def set_powered(
        self, adapter_path: str, powered: bool, reply: ReplyCallback, error: ErrorCallback
    ) -> None: ...

    def start_discovery(
        self, adapter_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None: ...

    def stop_discovery(
        self, adapter_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None: ...

    def pair(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None: ...

    def cancel_pairing(
        self, device_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None: ...

    def set_trusted(
        self, device_path: str, trusted: bool, reply: ReplyCallback, error: ErrorCallback
    ) -> None: ...

    def connect(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None: ...

    def disconnect(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None: ...

    def remove_device(
        self, adapter_path: str, device_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None: ...

    def respond_pairing(self, request_id: int, *, accepted: bool, secret: str = "") -> None: ...
