"""Serviço de Bluetooth desacoplado de interface gráfica (`BluetoothService`, 1.1.0).

Orquestra o transporte BlueZ (`BluetoothTransport`), o estado/desbloqueio de `/dev/rfkill` e a
leitura de bateria de `/sys/class/power_supply/` + `org.bluez.Battery1`, entregando apenas
`BluetoothSnapshot` imutáveis por callback.

Não importa GTK nem `gi`: o agendamento (`call_soon`, `set_timer`, `cancel_timer`) é injetado da
mesma forma que em `devices/hotplug.py` (com fallback Python puro para uso sem tela ou em testes).
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable

from ..power_supply import SYS_CLASS_POWER_SUPPLY, read_batteries_by_address
from . import rules
from .bluez_dbus import BluezDbusTransport
from .rfkill import DEV_RFKILL, RfkillState, read_bluetooth_rfkill, unblock_bluetooth_soft
from .ssp_helper import (
    DEFAULT_UNIT_PATH,
    is_ssp_workaround_enabled,
    set_ssp_workaround_privileged,
)
from .rules import (
    AdapterSnapshot,
    BatteryInfo,
    BluetoothDevice,
    BluetoothError,
    BluetoothSnapshot,
    BusyAction,
    DeviceFilter,
    ErrorCode,
    PairingRequest,
)
from .transport import BluetoothTransport, RawAdapterState, RawDeviceState, TransportError

LOG = logging.getLogger("fastpad.bluetooth.service")

SnapshotCallback = Callable[[BluetoothSnapshot], None]


class _DefaultScheduler:
    """Agendador Python puro usado quando nenhum laço externo (como GLib) é injetado."""

    def __init__(self):
        self._lock = threading.Lock()
        self._timers: set[threading.Timer] = set()
        self._closed = False

    def call_soon(self, callback: Callable[..., object], *args) -> None:
        if self._closed:
            return
        callback(*args)

    def set_timer(self, delay_ms: int, callback: Callable[[], object]) -> threading.Timer | None:
        with self._lock:
            if self._closed:
                return None
            holder: list[threading.Timer] = []

            def _run():
                with self._lock:
                    if holder:
                        self._timers.discard(holder[0])
                    if self._closed:
                        return
                callback()

            timer = threading.Timer(max(0.0, delay_ms / 1000.0), _run)
            timer.daemon = True
            holder.append(timer)
            self._timers.add(timer)
            timer.start()
            return timer

    def cancel_timer(self, handle: object) -> None:
        if isinstance(handle, threading.Timer):
            handle.cancel()
            with self._lock:
                self._timers.discard(handle)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            timers = list(self._timers)
            self._timers.clear()
        for timer in timers:
            timer.cancel()


class BluetoothService:
    """Serviço reativo de Bluetooth (modo passivo em `start`, busca temporizada em `start_discovery`)."""

    def __init__(
        self,
        transport: BluetoothTransport | None = None,
        *,
        on_change: SnapshotCallback | None = None,
        call_soon: Callable[..., object] | None = None,
        set_timer: Callable[[int, Callable[[], object]], object] | None = None,
        cancel_timer: Callable[[object], object] | None = None,
        external_glib_loop: bool = False,
        sys_root: Path | str = SYS_CLASS_POWER_SUPPLY,
        rfkill_path: Path | str = DEV_RFKILL,
        ssp_unit_path: Path | str = DEFAULT_UNIT_PATH,
        ssp_toggler: Callable[[bool], tuple[bool, ErrorCode | None, str]] | None = None,
        discovery_timeout_ms: int = 30_000,
        battery_retry_ms: int = 1_500,
        battery_poll_ms: int = 30_000,
    ):
        self._default_scheduler = (
            _DefaultScheduler()
            if (call_soon is None or set_timer is None or cancel_timer is None)
            else None
        )
        self._call_soon = call_soon or self._default_scheduler.call_soon
        self._set_timer = set_timer or self._default_scheduler.set_timer
        self._cancel_timer = cancel_timer or self._default_scheduler.cancel_timer
        self._transport: BluetoothTransport = (
            transport
            if transport is not None
            else BluezDbusTransport(external_glib_loop=external_glib_loop)
        )
        self._sys_root = Path(sys_root)
        self._rfkill_path = Path(rfkill_path)
        self._ssp_unit_path = Path(ssp_unit_path)
        self._ssp_toggler = ssp_toggler or (lambda enabled: set_ssp_workaround_privileged(enabled))
        self._discovery_timeout_ms = int(discovery_timeout_ms)
        self._battery_retry_ms = int(battery_retry_ms)
        self._battery_poll_ms = int(battery_poll_ms)

        self._listeners: list[SnapshotCallback] = [on_change] if on_change is not None else []
        self._started = False
        self._closed = False
        self._available = False
        self._unavailable_code: ErrorCode | None = None
        self._rfkill = RfkillState()
        self._sysfs_batteries: dict[str, BatteryInfo] = {}
        self._busy_by_address: dict[str, BusyAction] = {}
        self._user_initiated_paths: set[str] = set()
        self._connected_addresses: set[str] = set()
        self._pairing_request: PairingRequest | None = None
        self._last_error: BluetoothError | None = None
        self._ssp_workaround_enabled = False
        self._ssp_workaround_busy = False
        self._power_busy = False
        self._own_discovery = False
        self._discovery_starting = False
        self._discovery_timer: object | None = None
        self._battery_retry_timer: object | None = None
        self._battery_poll_timer: object | None = None
        self._snapshot = BluetoothSnapshot(available=False, unavailable_code="SERVICE_UNAVAILABLE")

    @property
    def snapshot(self) -> BluetoothSnapshot:
        return self._snapshot

    def devices(self, mode: DeviceFilter = "peripherals") -> tuple[BluetoothDevice, ...]:
        """Devolve os dispositivos do snapshot atual filtrados e ordenados por `mode`."""
        return rules.filter_devices(self._snapshot.devices, mode)

    def subscribe(self, callback: SnapshotCallback) -> Callable[[], None]:
        """Registra um ouvinte de snapshots e devolve função para desinscrever."""
        self._listeners.append(callback)

        def _unsubscribe() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)

        return _unsubscribe

    # --- ciclo de vida -----------------------------------------------------------------------------
    def start(self) -> BluetoothSnapshot:
        """Inicia observação passiva (sem ativar busca de rádio)."""
        if self._started or self._closed:
            return self._snapshot
        self._started = True
        self._rfkill = read_bluetooth_rfkill(self._rfkill_path)
        self._sysfs_batteries = read_batteries_by_address(self._sys_root)
        self._ssp_workaround_enabled = is_ssp_workaround_enabled(self._ssp_unit_path)
        try:
            self._transport.start(
                on_state_changed=lambda: self._schedule(self._on_transport_changed),
                on_pairing_request=lambda req: self._schedule(self._on_pairing_request, req),
                is_user_initiated=lambda path: path in self._user_initiated_paths,
            )
            self._available = True
            self._unavailable_code = None
        except TransportError as err:
            LOG.warning("BLUETOOTH service unavailable: %s", err)
            self._available = False
            self._unavailable_code = "SERVICE_UNAVAILABLE"
            self._rebuild_and_emit()
            return self._snapshot
        except Exception as exc:
            LOG.warning("BLUETOOTH unexpected failure starting transport: %s", exc)
            self._available = False
            self._unavailable_code = "SERVICE_UNAVAILABLE"
            self._rebuild_and_emit()
            return self._snapshot

        self._rebuild_and_emit()
        self._arm_battery_poll()
        return self._snapshot

    def retry(self) -> BluetoothSnapshot:
        """Tenta de novo quando o serviço não respondeu ao abrir: o BlueZ pode ter sido instalado depois."""
        if self._closed or self._available:
            return self._snapshot
        self._started = False
        return self.start()

    def refresh_ssp_workaround(self) -> None:
        """Relê se o contorno está instalado, depois de "Preparar o sistema"."""
        self._ssp_workaround_enabled = is_ssp_workaround_enabled(self._ssp_unit_path)
        self._rebuild_and_emit()

    def close(self) -> None:
        """Encerra busca própria, timers, agente D-Bus e conexão privada."""
        if self._closed:
            return
        self._closed = True
        for attr in ("_discovery_timer", "_battery_retry_timer", "_battery_poll_timer"):
            self._clear_timer(attr)

        adapter = self._snapshot.adapter
        if self._own_discovery and adapter is not None and adapter.discovering:
            self._own_discovery = False
            try:
                self._transport.stop_discovery(adapter.path, lambda: None, lambda _err: None)
            except Exception:
                pass

        try:
            self._transport.close()
        except Exception:
            LOG.debug("BLUETOOTH error closing transport", exc_info=True)

        if self._default_scheduler is not None:
            self._default_scheduler.close()
        self._listeners.clear()
        self._user_initiated_paths.clear()
        self._busy_by_address.clear()

    # --- agendamento seguro (compatível com GLib.idle_add / timeout_add, que exigem retorno False) -
    def _schedule(self, fn: Callable[..., None], *args) -> None:
        if self._closed:
            return

        def _once():
            if not self._closed:
                fn(*args)
            return False

        self._call_soon(_once)

    def _clear_timer(self, attr: str) -> None:
        handle = getattr(self, attr)
        if handle is not None:
            setattr(self, attr, None)
            try:
                self._cancel_timer(handle)
            except Exception:
                pass

    def _arm_discovery_timeout(self, timeout_ms: int) -> None:
        self._clear_timer("_discovery_timer")
        if self._closed or timeout_ms <= 0:
            return

        def _expire():
            self._discovery_timer = None
            if not self._closed and self._own_discovery:
                self.stop_discovery()
            return False

        self._discovery_timer = self._set_timer(timeout_ms, _expire)

    def _arm_battery_retry(self) -> None:
        self._clear_timer("_battery_retry_timer")
        if self._closed or self._battery_retry_ms <= 0:
            return

        def _retry():
            self._battery_retry_timer = None
            if not self._closed:
                self.refresh_batteries()
            return False

        self._battery_retry_timer = self._set_timer(self._battery_retry_ms, _retry)

    def _arm_battery_poll(self) -> None:
        self._clear_timer("_battery_poll_timer")
        if self._closed or not self._available or self._battery_poll_ms <= 0:
            return

        def _poll():
            self._battery_poll_timer = None
            if not self._closed and self._available:
                self.refresh_batteries()
                self._arm_battery_poll()
            return False

        self._battery_poll_timer = self._set_timer(self._battery_poll_ms, _poll)

    # --- reconstrução de snapshot ------------------------------------------------------------------
    def _on_transport_changed(self) -> None:
        if self._closed:
            return
        self._rfkill = read_bluetooth_rfkill(self._rfkill_path)
        self._sysfs_batteries = read_batteries_by_address(self._sys_root)
        self._rebuild_and_emit()

    def _on_pairing_request(self, request: PairingRequest | None) -> None:
        if self._closed:
            return
        self._pairing_request = request
        self._rebuild_and_emit()

    def refresh_batteries(self) -> None:
        """Relê `/sys/class/power_supply/` e emite novo snapshot apenas se algo mudou."""
        if self._closed:
            return
        updated = read_batteries_by_address(self._sys_root)
        if updated != self._sysfs_batteries:
            self._sysfs_batteries = updated
            self._rebuild_and_emit()

    def clear_error(self) -> None:
        if self._last_error is not None:
            self._last_error = None
            self._rebuild_and_emit()

    def clear_error(self) -> None:
        """Antes de uma ação do usuário: o erro dela conta como novo, mesmo igual ao anterior."""
        self._last_error = None

    def _record_error(
        self, code: ErrorCode, *, detail: str = "", address: str = "", operation: str = ""
    ) -> None:
        self._last_error = BluetoothError(
            code=code, detail=detail, address=address, operation=operation
        )
        self._rebuild_and_emit()

    def _handle_transport_error(
        self, err: TransportError, *, operation: str, address: str = ""
    ) -> None:
        if self._closed:
            return
        self._rfkill = read_bluetooth_rfkill(self._rfkill_path)
        adapter = self._snapshot.adapter
        powered = adapter.powered if adapter is not None else False
        code = rules.classify_dbus_error(
            err.error_name,
            err.message,
            adapter_powered=powered or operation == "set_powered",
            rfkill_hard_blocked=self._rfkill.hard_blocked,
        )
        if address:
            self._busy_by_address.pop(address, None)
        self._record_error(code, detail=err.message, address=address, operation=operation)

    def _build_snapshot(
        self, raw_adapter: RawAdapterState | None, raw_devices: tuple[RawDeviceState, ...]
    ) -> BluetoothSnapshot:
        if not self._available:
            return BluetoothSnapshot(
                available=False,
                adapter=None,
                devices=(),
                pairing_request=None,
                last_error=self._last_error,
                unavailable_code=self._unavailable_code or "SERVICE_UNAVAILABLE",
                ssp_workaround_enabled=self._ssp_workaround_enabled,
                ssp_workaround_busy=self._ssp_workaround_busy,
            )
        if raw_adapter is None:
            return BluetoothSnapshot(
                available=True,
                adapter=None,
                devices=(),
                pairing_request=None,
                last_error=self._last_error,
                unavailable_code="NO_ADAPTER",
                ssp_workaround_enabled=self._ssp_workaround_enabled,
                ssp_workaround_busy=self._ssp_workaround_busy,
            )

        adapter = AdapterSnapshot(
            path=raw_adapter.path,
            address=raw_adapter.address,
            name=raw_adapter.name,
            powered=raw_adapter.powered,
            discovering=raw_adapter.discovering,
            rfkill_soft_blocked=self._rfkill.soft_blocked,
            rfkill_hard_blocked=self._rfkill.hard_blocked,
        )
        built_devices: list[BluetoothDevice] = []
        now_connected: set[str] = set()
        for raw in raw_devices:
            norm_addr = rules.normalize_address(raw.address) or raw.address.strip()
            if raw.connected and norm_addr:
                now_connected.add(norm_addr)
            built_devices.append(
                rules.build_device(
                    path=raw.path,
                    address=norm_addr,
                    name=raw.name,
                    alias=raw.alias,
                    icon=raw.icon,
                    device_class=raw.device_class,
                    appearance=raw.appearance,
                    uuids=raw.uuids,
                    paired=raw.paired,
                    trusted=raw.trusted,
                    connected=raw.connected,
                    rssi=raw.rssi,
                    sysfs_battery=self._sysfs_batteries.get(norm_addr),
                    bluez_battery_percent=raw.battery_percent,
                    busy_action=self._busy_by_address.get(norm_addr),
                )
            )
        newly_connected = now_connected - self._connected_addresses
        self._connected_addresses = now_connected
        if newly_connected:
            # O driver HID cria o nó `/sys/class/power_supply/*` centenas de ms após Connected=True.
            self._arm_battery_retry()

        if not adapter.discovering and not self._own_discovery:
            self._clear_timer("_discovery_timer")

        return BluetoothSnapshot(
            available=True,
            adapter=adapter,
            devices=rules.sort_devices(built_devices),
            pairing_request=self._pairing_request,
            last_error=self._last_error,
            unavailable_code=None,
            ssp_workaround_enabled=self._ssp_workaround_enabled,
            ssp_workaround_busy=self._ssp_workaround_busy,
            power_busy=self._power_busy,
        )

    def _rebuild_and_emit(self) -> None:
        if self._closed:
            return
        if self._available:
            raw_adapter, raw_devices = self._transport.get_state()
        else:
            raw_adapter, raw_devices = None, ()
        new_snapshot = self._build_snapshot(raw_adapter, raw_devices)
        if new_snapshot == self._snapshot and self._started:
            self._snapshot = new_snapshot
        self._snapshot = new_snapshot
        for listener in list(self._listeners):
            try:
                listener(new_snapshot)
            except Exception:
                LOG.exception("BLUETOOTH listener failed handling snapshot")

    # --- operações do usuário ----------------------------------------------------------------------
    def _find_raw_device(self, address: str) -> tuple[RawAdapterState | None, RawDeviceState | None]:
        norm = rules.normalize_address(address) or str(address or "").strip()
        raw_adapter, raw_devices = self._transport.get_state()
        for dev in raw_devices:
            dev_addr = rules.normalize_address(dev.address) or dev.address.strip()
            if dev_addr == norm:
                return raw_adapter, dev
        return raw_adapter, None

    def _require_ready_adapter(self, operation: str, *, need_powered: bool = True) -> RawAdapterState | None:
        if not self._available:
            self._record_error("SERVICE_UNAVAILABLE", operation=operation)
            return None
        raw_adapter, _ = self._transport.get_state()
        if raw_adapter is None:
            self._record_error("NO_ADAPTER", operation=operation)
            return None
        self._rfkill = read_bluetooth_rfkill(self._rfkill_path)
        if need_powered and not raw_adapter.powered:
            code: ErrorCode = (
                "RFKILL_HARD_BLOCKED" if self._rfkill.hard_blocked else "ADAPTER_OFF"
            )
            self._record_error(code, operation=operation)
            return None
        return raw_adapter

    def set_powered(self, powered: bool) -> None:
        """Liga ou desliga o adaptador (removendo *soft-block* de `rfkill` automaticamente ao ligar)."""
        if not self._available:
            self._record_error("SERVICE_UNAVAILABLE", operation="set_powered")
            return
        raw_adapter, _ = self._transport.get_state()
        if raw_adapter is None:
            self._record_error("NO_ADAPTER", operation="set_powered")
            return
        if self._power_busy:
            self._record_error("BUSY", operation="set_powered")
            return
        self._last_error = None
        if powered:
            self._rfkill = read_bluetooth_rfkill(self._rfkill_path)
            if self._rfkill.hard_blocked:
                self._record_error("RFKILL_HARD_BLOCKED", operation="set_powered")
                return
            if self._rfkill.soft_blocked:
                unblock_bluetooth_soft(self._rfkill_path)
                self._rfkill = read_bluetooth_rfkill(self._rfkill_path)
        else:
            self._own_discovery = False
            self._clear_timer("_discovery_timer")

        self._power_busy = True
        self._rebuild_and_emit()

        def _finish(err: TransportError | None = None) -> None:
            self._power_busy = False
            if err is None:
                self._on_transport_changed()
            else:
                self._handle_transport_error(err, operation="set_powered")

        self._transport.set_powered(
            raw_adapter.path,
            bool(powered),
            reply=lambda: self._schedule(_finish),
            error=lambda err: self._schedule(_finish, err),
        )

    def start_discovery(self, timeout_ms: int | None = None) -> None:
        """Inicia busca de periféricos com encerramento automático após `timeout_ms` (padrão 30 s)."""
        raw_adapter = self._require_ready_adapter("start_discovery", need_powered=True)
        if raw_adapter is None:
            return
        if self._discovery_starting:
            return                      # apertado de novo antes de o BlueZ responder
        self._last_error = None
        self._own_discovery = self._discovery_starting = True
        effective_timeout = self._discovery_timeout_ms if timeout_ms is None else int(timeout_ms)
        self._arm_discovery_timeout(effective_timeout)
        self._transport.start_discovery(
            raw_adapter.path,
            reply=lambda: self._schedule(self._on_discovery_started),
            error=lambda err: self._schedule(self._on_discovery_start_error, err),
        )

    def _on_discovery_started(self) -> None:
        self._discovery_starting = False
        self._on_transport_changed()

    def _on_discovery_start_error(self, err: TransportError) -> None:
        self._discovery_starting = False
        if err.error_name == "org.bluez.Error.InProgress":
            self._on_transport_changed()        # a busca já corre: o prazo dela continua valendo
            return
        self._own_discovery = False
        self._clear_timer("_discovery_timer")
        self._handle_transport_error(err, operation="start_discovery")

    def stop_discovery(self) -> None:
        """Interrompe a busca ativa no adaptador."""
        self._own_discovery = False
        self._clear_timer("_discovery_timer")
        if not self._available:
            return
        raw_adapter, _ = self._transport.get_state()
        if raw_adapter is None or not raw_adapter.discovering:
            self._rebuild_and_emit()
            return
        self._transport.stop_discovery(
            raw_adapter.path,
            reply=lambda: self._schedule(self._on_transport_changed),
            error=lambda _err: self._schedule(self._on_transport_changed),
        )

    def _pause_discovery_then(self, raw_adapter: RawAdapterState, action: Callable[[], None]) -> None:
        """Pausa `Discovery` antes de `Pair()`/`Connect()` para evitar falhas de handshake HCI."""
        self._clear_timer("_discovery_timer")
        was_discovering = raw_adapter.discovering or self._own_discovery
        self._own_discovery = False
        if not was_discovering:
            action()
            return
        self._transport.stop_discovery(
            raw_adapter.path,
            reply=lambda: self._schedule(action),
            error=lambda _err: self._schedule(action),
        )

    def pair_and_connect(self, address: str) -> None:
        """Pareia (se ainda não pareado), marca `Trusted = True` e conecta o periférico."""
        raw_adapter = self._require_ready_adapter("pair_and_connect", need_powered=True)
        if raw_adapter is None:
            return
        _, raw_dev = self._find_raw_device(address)
        norm_addr = rules.normalize_address(address) or str(address or "").strip()
        if raw_dev is None:
            self._record_error("FAILED", address=norm_addr, operation="pair_and_connect")
            return
        if norm_addr in self._busy_by_address:
            self._record_error("BUSY", address=norm_addr, operation="pair_and_connect")
            return

        self._last_error = None
        self._user_initiated_paths.add(raw_dev.path)
        initial_action: BusyAction = "connecting" if raw_dev.paired else "pairing"
        self._busy_by_address[norm_addr] = initial_action
        self._rebuild_and_emit()

        def _finish_connect() -> None:
            self._busy_by_address.pop(norm_addr, None)
            self._sysfs_batteries = read_batteries_by_address(self._sys_root)
            self._arm_battery_retry()
            self._rebuild_and_emit()

        def _do_connect() -> None:
            if self._closed:
                return
            self._busy_by_address[norm_addr] = "connecting"
            self._rebuild_and_emit()
            self._transport.connect(
                raw_dev.path,
                reply=lambda: self._schedule(_finish_connect),
                error=lambda err: self._schedule(
                    self._handle_transport_error,
                    err,
                    operation="connect",
                    address=norm_addr,
                ),
            )

        def _do_trust_and_connect() -> None:
            if self._closed:
                return
            if self._pairing_request is not None and self._pairing_request.device_path == raw_dev.path:
                self._pairing_request = None
            self._transport.set_trusted(
                raw_dev.path,
                True,
                reply=lambda: self._schedule(_do_connect),
                error=lambda _err: self._schedule(_do_connect),
            )

        def _do_pair_or_connect() -> None:
            if self._closed:
                return
            if raw_dev.paired:
                _do_trust_and_connect()
                return
            self._transport.pair(
                raw_dev.path,
                reply=lambda: self._schedule(_do_trust_and_connect),
                error=lambda err: self._schedule(
                    self._on_pair_failed, err, raw_dev.path, norm_addr
                ),
            )

        self._pause_discovery_then(raw_adapter, _do_pair_or_connect)

    def _on_pair_failed(self, err: TransportError, device_path: str, norm_addr: str) -> None:
        if self._pairing_request is not None and self._pairing_request.device_path == device_path:
            self._pairing_request = None
        self._handle_transport_error(err, operation="pair", address=norm_addr)

    def connect(self, address: str) -> None:
        """Conecta um dispositivo (se ainda não pareado, executa o fluxo completo `pair_and_connect`)."""
        _, raw_dev = self._find_raw_device(address)
        if raw_dev is not None and not raw_dev.paired:
            self.pair_and_connect(address)
            return
        raw_adapter = self._require_ready_adapter("connect", need_powered=True)
        if raw_adapter is None:
            return
        norm_addr = rules.normalize_address(address) or str(address or "").strip()
        if raw_dev is None:
            self._record_error("FAILED", address=norm_addr, operation="connect")
            return
        if norm_addr in self._busy_by_address:
            self._record_error("BUSY", address=norm_addr, operation="connect")
            return

        self._last_error = None
        self._user_initiated_paths.add(raw_dev.path)
        self._busy_by_address[norm_addr] = "connecting"
        self._rebuild_and_emit()

        def _finish() -> None:
            self._busy_by_address.pop(norm_addr, None)
            self._sysfs_batteries = read_batteries_by_address(self._sys_root)
            self._arm_battery_retry()
            self._rebuild_and_emit()

        def _run() -> None:
            if self._closed:
                return
            self._transport.connect(
                raw_dev.path,
                reply=lambda: self._schedule(_finish),
                error=lambda err: self._schedule(
                    self._handle_transport_error, err, operation="connect", address=norm_addr
                ),
            )

        self._pause_discovery_then(raw_adapter, _run)

    def disconnect(self, address: str) -> None:
        """Desconecta um dispositivo conectado sem remover o pareamento."""
        raw_adapter = self._require_ready_adapter("disconnect", need_powered=False)
        if raw_adapter is None:
            return
        _, raw_dev = self._find_raw_device(address)
        norm_addr = rules.normalize_address(address) or str(address or "").strip()
        if raw_dev is None:
            self._record_error("FAILED", address=norm_addr, operation="disconnect")
            return
        if norm_addr in self._busy_by_address:
            self._record_error("BUSY", address=norm_addr, operation="disconnect")
            return

        self._last_error = None
        self._busy_by_address[norm_addr] = "disconnecting"
        self._rebuild_and_emit()

        def _finish() -> None:
            self._busy_by_address.pop(norm_addr, None)
            self._rebuild_and_emit()

        self._transport.disconnect(
            raw_dev.path,
            reply=lambda: self._schedule(_finish),
            error=lambda err: self._schedule(
                self._handle_transport_error, err, operation="disconnect", address=norm_addr
            ),
        )

    def set_auto_reconnect(self, address: str, enabled: bool) -> None:
        """Permite ou não que o dispositivo pareado reconecte sozinho (`Device1.Trusted`, guardado pelo BlueZ)."""
        if self._require_ready_adapter("set_auto_reconnect", need_powered=False) is None:
            return
        _, raw_dev = self._find_raw_device(address)
        norm_addr = rules.normalize_address(address) or str(address or "").strip()
        if raw_dev is None or not raw_dev.paired:
            self._record_error("FAILED", address=norm_addr, operation="set_auto_reconnect")
            return
        self._last_error = None
        if not enabled:
            # Sem isto, o agente desta janela aceitaria a reconexão de quem foi conectado por ela.
            self._user_initiated_paths.discard(raw_dev.path)
        self._transport.set_trusted(
            raw_dev.path,
            bool(enabled),
            reply=lambda: self._schedule(self._on_transport_changed),
            error=lambda err: self._schedule(
                self._handle_transport_error, err, operation="set_auto_reconnect", address=norm_addr
            ),
        )

    def remove_device(self, address: str) -> None:
        """Remove ("Esquece") o dispositivo do adaptador no BlueZ (`Adapter1.RemoveDevice`)."""
        raw_adapter = self._require_ready_adapter("remove_device", need_powered=False)
        if raw_adapter is None:
            return
        _, raw_dev = self._find_raw_device(address)
        norm_addr = rules.normalize_address(address) or str(address or "").strip()
        if raw_dev is None:
            self._record_error("FAILED", address=norm_addr, operation="remove_device")
            return
        if norm_addr in self._busy_by_address:
            self._record_error("BUSY", address=norm_addr, operation="remove_device")
            return

        self._last_error = None
        self._user_initiated_paths.discard(raw_dev.path)
        self._busy_by_address[norm_addr] = "removing"
        self._rebuild_and_emit()

        def _finish() -> None:
            self._busy_by_address.pop(norm_addr, None)
            self._rebuild_and_emit()

        self._transport.remove_device(
            raw_adapter.path,
            raw_dev.path,
            reply=lambda: self._schedule(_finish),
            error=lambda err: self._schedule(
                self._handle_transport_error, err, operation="remove_device", address=norm_addr
            ),
        )

    def respond_pairing(self, request_id: int, *, accepted: bool, secret: str = "") -> None:
        """Responde a um `PairingRequest` ativo (confirmação Sim/Não ou entrada de PIN/passkey)."""
        active = self._pairing_request
        if active is not None and active.request_id == request_id:
            self._pairing_request = None
            if not accepted and active.mode == "display_only":
                norm_addr = rules.normalize_address(active.address) or active.address.strip()
                self._busy_by_address.pop(norm_addr, None)
                self._rebuild_and_emit()
                self._transport.cancel_pairing(
                    active.device_path,
                    reply=lambda: self._schedule(self._on_transport_changed),
                    error=lambda _err: self._schedule(self._on_transport_changed),
                )
                return
            self._rebuild_and_emit()
        self._transport.respond_pairing(request_id, accepted=accepted, secret=secret)

    def set_ssp_workaround(self, enabled: bool) -> None:
        """Ativa ou desativa o contorno `PSM 17` / SSP sem travar o laço principal da interface."""
        want = bool(enabled)
        if self._ssp_workaround_busy:
            self._record_error("BUSY", operation="set_ssp_workaround")
            return
        if want == self._ssp_workaround_enabled:
            return
        self._last_error = None
        self._ssp_workaround_busy = True
        self._rebuild_and_emit()

        def _worker() -> None:
            try:
                ok, err_code, detail = self._ssp_toggler(want)
            except Exception as exc:
                ok, err_code, detail = False, "FAILED", str(exc)
            self._schedule(self._on_ssp_workaround_done, want, ok, err_code, detail)

        threading.Thread(target=_worker, name="fastpad-bt-ssp-toggle", daemon=True).start()

    def _on_ssp_workaround_done(
        self,
        want: bool,
        ok: bool,
        err_code: ErrorCode | None,
        detail: str,
    ) -> None:
        if self._closed:
            return
        self._ssp_workaround_busy = False
        if self._ssp_unit_path.is_file() != want and ok:
            # Quando um `ssp_toggler` customizado de teste não cria o arquivo, confia no retorno `ok`.
            self._ssp_workaround_enabled = want
        else:
            self._ssp_workaround_enabled = (
                is_ssp_workaround_enabled(self._ssp_unit_path) if not ok else want
            )
        if not ok:
            self._record_error(
                err_code or "FAILED", detail=detail, operation="set_ssp_workaround"
            )
            return
        self._rebuild_and_emit()
