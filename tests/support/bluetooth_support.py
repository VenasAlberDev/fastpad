"""Dublês reutilizáveis de Bluetooth (`FakeBluetoothTransport` e `ManualScheduler`) para testes.

Permitem exercitar `BluetoothService` e qualquer interface gráfica no Xvfb de forma 100%
determinística (simulando atraso de `Pair`/`Connect`, os 3 modos de `PairingRequest`, bateria
`Battery1` e erros do BlueZ) sem tocar no D-Bus nem no Bluetooth real do computador.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Callable

from devices.bluetooth import rules
from devices.bluetooth.rules import PairingMode, PairingRequest, SecretKind
from devices.bluetooth.transport import (
    ErrorCallback,
    RawAdapterState,
    RawDeviceState,
    ReplyCallback,
    TransportError,
)


def isolated_service(transport, folder: Path, scheduler: "ManualScheduler | None" = None, **options):
    """`BluetoothService` sobre `transport`, com `/sys/class/power_supply`, `/dev/rfkill` e unidade SSP falsos em
    `folder` e o agendamento manual: nada do sistema real é lido nem acionado."""
    from devices.bluetooth.service import BluetoothService
    scheduler = scheduler or ManualScheduler()
    sys_root = Path(folder) / "power_supply"
    sys_root.mkdir(parents=True, exist_ok=True)
    rfkill_file = Path(folder) / "rfkill"
    if not rfkill_file.exists():
        rfkill_file.write_bytes(b"")
    ssp_unit = options.pop("ssp_unit_path", Path(folder) / "fastpad-bt-ssp.service")

    def _fake_ssp_toggler(enabled: bool):
        if enabled:
            Path(ssp_unit).write_text("[Unit]\n", encoding="utf-8")
        else:
            Path(ssp_unit).unlink(missing_ok=True)
        return True, None, ""

    ssp_toggler = options.pop("ssp_toggler", _fake_ssp_toggler)
    return BluetoothService(transport, call_soon=scheduler.call_soon, set_timer=scheduler.set_timer,
                            cancel_timer=scheduler.cancel_timer, sys_root=sys_root, rfkill_path=rfkill_file,
                            ssp_unit_path=ssp_unit, ssp_toggler=ssp_toggler, **options)


class ManualScheduler:
    """Relógio/fila determinísticos compatíveis com `call_soon`, `set_timer` e `cancel_timer`."""

    def __init__(self):
        self.now_ms = 0
        self._next_id = 1
        self._timers: dict[int, tuple[int, Callable[[], object]]] = {}

    def call_soon(self, callback: Callable[..., object], *args) -> int:
        callback(*args)
        return 0

    def set_timer(self, delay_ms: int, callback: Callable[[], object]) -> int:
        handle = self._next_id
        self._next_id += 1
        self._timers[handle] = (self.now_ms + max(0, int(delay_ms)), callback)
        return handle

    def cancel_timer(self, handle: object) -> bool:
        return self._timers.pop(handle, None) is not None  # type: ignore[arg-type]

    def advance(self, delta_ms: int) -> None:
        target = self.now_ms + max(0, int(delta_ms))
        while True:
            due = [
                (when, hid, cb)
                for hid, (when, cb) in self._timers.items()
                if when <= target
            ]
            if not due:
                break
            due.sort(key=lambda item: (item[0], item[1]))
            when, hid, cb = due[0]
            self._timers.pop(hid, None)
            self.now_ms = when
            cb()
        self.now_ms = target

    @property
    def active_timer_count(self) -> int:
        return len(self._timers)


class FakeBluetoothTransport:
    """Transporte BlueZ em memória com suporte a execução imediata ou pendente e `PairingRequest`."""

    def __init__(
        self,
        *,
        adapter: RawAdapterState | None = RawAdapterState(
            path="/org/bluez/hci0",
            address="AA:BB:CC:DD:EE:00",
            name="FastPad Host Adapter",
            powered=True,
            discovering=False,
        ),
        devices: list[RawDeviceState] | tuple[RawDeviceState, ...] = (),
        start_error: TransportError | None = None,
    ):
        self.adapter = adapter
        self.devices_by_path: dict[str, RawDeviceState] = {d.path: d for d in devices}
        self.start_error = start_error
        self.started = False
        self.closed = False
        self.calls: list[tuple] = []
        self.defer_operations: set[str] = set()
        self.pending_ops: list[tuple[str, ReplyCallback, ErrorCallback, Callable[[], None]]] = []
        self.next_errors: dict[str, TransportError] = {}
        self._pairing_prompts: dict[str, tuple[PairingMode, SecretKind | None, str]] = {}
        self._expected_secrets: dict[str, str] = {}
        self._active_interactive: tuple[int, str, ReplyCallback, ErrorCallback, str | None] | None = None
        self._next_req_id = 1
        self._on_state_changed: Callable[[], None] = lambda: None
        self._on_pairing_request: Callable[[PairingRequest | None], None] = lambda _r: None
        self._is_user_initiated: Callable[[str], bool] = lambda _p: False
        self.last_pairing_response: tuple[int, bool, str] | None = None

    @staticmethod
    def make_device(
        address: str,
        name: str = "",
        *,
        alias: str = "",
        icon: str = "",
        device_class: int | None = None,
        appearance: int | None = None,
        uuids: tuple[str, ...] = (),
        paired: bool = False,
        trusted: bool = False,
        connected: bool = False,
        rssi: int | None = -50,
        battery_percent: int | None = None,
        adapter_path: str = "/org/bluez/hci0",
    ) -> RawDeviceState:
        norm = rules.normalize_address(address) or address
        dev_path = f"{adapter_path}/dev_{norm.replace(':', '_')}"
        return RawDeviceState(
            path=dev_path,
            adapter_path=adapter_path,
            address=norm,
            name=name,
            alias=alias or (name if name else norm.replace(":", "-")),
            icon=icon,
            device_class=device_class,
            appearance=appearance,
            uuids=uuids,
            paired=paired,
            trusted=trusted,
            connected=connected,
            rssi=rssi,
            battery_percent=battery_percent,
        )

    def add_or_update_device(self, device: RawDeviceState) -> None:
        self.devices_by_path[device.path] = device
        if self.started and not self.closed:
            self._on_state_changed()

    def set_pairing_prompt(
        self,
        address: str,
        mode: PairingMode,
        *,
        secret_kind: SecretKind | None = "pin",
        code: str = "",
        expected_secret: str | None = None,
    ) -> None:
        norm = rules.normalize_address(address)
        self._pairing_prompts[norm] = (mode, secret_kind, code)
        if expected_secret is not None:
            self._expected_secrets[norm] = expected_secret

    def start(
        self,
        *,
        on_state_changed: Callable[[], None],
        on_pairing_request: Callable[[PairingRequest | None], None],
        is_user_initiated: Callable[[str], bool],
    ) -> None:
        self.calls.append(("start",))
        if self.start_error is not None:
            raise self.start_error
        self.started = True
        self.closed = False
        self._on_state_changed = on_state_changed
        self._on_pairing_request = on_pairing_request
        self._is_user_initiated = is_user_initiated

    def close(self) -> None:
        self.calls.append(("close",))
        self.closed = True

    def get_state(self) -> tuple[RawAdapterState | None, tuple[RawDeviceState, ...]]:
        return self.adapter, tuple(self.devices_by_path.values())

    def _run_op(
        self, op_name: str, mutate: Callable[[], None], reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        err = self.next_errors.pop(op_name, None)
        if op_name in self.defer_operations:
            self.pending_ops.append((op_name, reply, error, mutate))
            return
        if err is not None:
            error(err)
            return
        mutate()
        reply()

    def flush_next_pending(self, *, error: TransportError | None = None) -> str:
        op_name, reply, err_cb, mutate = self.pending_ops.pop(0)
        if error is not None:
            err_cb(error)
        else:
            mutate()
            reply()
        return op_name

    def set_powered(
        self, adapter_path: str, powered: bool, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self.calls.append(("set_powered", adapter_path, powered))

        def _mutate():
            if self.adapter is not None:
                disc = self.adapter.discovering and bool(powered)
                self.adapter = replace(self.adapter, powered=bool(powered), discovering=disc)

        self._run_op("set_powered", _mutate, reply, error)

    def start_discovery(
        self, adapter_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self.calls.append(("start_discovery", adapter_path))

        def _mutate():
            if self.adapter is not None:
                self.adapter = replace(self.adapter, discovering=True)

        self._run_op("start_discovery", _mutate, reply, error)

    def stop_discovery(
        self, adapter_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self.calls.append(("stop_discovery", adapter_path))

        def _mutate():
            if self.adapter is not None:
                self.adapter = replace(self.adapter, discovering=False)

        self._run_op("stop_discovery", _mutate, reply, error)

    def pair(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None:
        self.calls.append(("pair", device_path))
        dev = self.devices_by_path.get(device_path)
        if dev is None:
            error(TransportError("org.bluez.Error.DoesNotExist", "missing"))
            return
        prompt = self._pairing_prompts.get(rules.normalize_address(dev.address))
        if prompt is not None:
            mode, secret_kind, code = prompt
            req_id = self._next_req_id
            self._next_req_id += 1
            request = PairingRequest(
                request_id=req_id,
                device_path=device_path,
                address=dev.address,
                device_name=rules.display_name(dev.name, dev.alias, dev.address),
                mode=mode,
                secret_kind=secret_kind,
                code=code,
            )
            self._on_pairing_request(request)
            if mode == "display_only":
                # Em display_only, o teclado físico digita o código enquanto Pair() continua pendente.
                self.pending_ops.append(
                    ("pair", reply, error, lambda: self._mark_paired(device_path))
                )
                return
            expected = self._expected_secrets.get(rules.normalize_address(dev.address))
            self._active_interactive = (req_id, device_path, reply, error, expected)
            return

        self._run_op("pair", lambda: self._mark_paired(device_path), reply, error)

    def _mark_paired(self, device_path: str) -> None:
        dev = self.devices_by_path.get(device_path)
        if dev is not None:
            self.devices_by_path[device_path] = replace(dev, paired=True)

    def cancel_pairing(
        self, device_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self.calls.append(("cancel_pairing", device_path))
        self._active_interactive = None
        self._on_pairing_request(None)
        reply()

    def set_trusted(
        self, device_path: str, trusted: bool, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self.calls.append(("set_trusted", device_path, trusted))

        def _mutate():
            dev = self.devices_by_path.get(device_path)
            if dev is not None:
                self.devices_by_path[device_path] = replace(dev, trusted=bool(trusted))

        self._run_op("set_trusted", _mutate, reply, error)

    def connect(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None:
        self.calls.append(("connect", device_path))

        def _mutate():
            dev = self.devices_by_path.get(device_path)
            if dev is not None:
                self.devices_by_path[device_path] = replace(dev, connected=True)

        self._run_op("connect", _mutate, reply, error)

    def disconnect(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None:
        self.calls.append(("disconnect", device_path))

        def _mutate():
            dev = self.devices_by_path.get(device_path)
            if dev is not None:
                self.devices_by_path[device_path] = replace(dev, connected=False)

        self._run_op("disconnect", _mutate, reply, error)

    def remove_device(
        self, adapter_path: str, device_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self.calls.append(("remove_device", adapter_path, device_path))

        def _mutate():
            self.devices_by_path.pop(device_path, None)

        self._run_op("remove_device", _mutate, reply, error)

    def respond_pairing(self, request_id: int, *, accepted: bool, secret: str = "") -> None:
        self.calls.append(("respond_pairing", request_id, accepted, secret))
        self.last_pairing_response = (request_id, accepted, secret)
        if self._active_interactive is None:
            return
        active_id, device_path, reply, error, expected = self._active_interactive
        if active_id != request_id:
            return
        self._active_interactive = None
        if not accepted:
            error(TransportError("org.bluez.Error.AuthenticationRejected", "rejected"))
            return
        if expected is not None and secret != expected:
            error(TransportError("org.bluez.Error.AuthenticationFailed", "wrong pin"))
            return
        self._mark_paired(device_path)
        reply()
