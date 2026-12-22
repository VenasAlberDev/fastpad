"""Transporte D-Bus sobre o BlueZ (`org.bluez`) e agente de sessão `org.bluez.Agent1` (1.1.0).

Usa exclusivamente `python3-dbus` (sem importar GTK/`gi`), mantendo uma `BusConnection` privada
que é encerrada por completo em `close()`. Quando não há um laço GLib externo na aplicação, bombeia
o contexto da `DBusGMainLoop` numa thread própria via `libglib-2.0.so.0` (`ctypes`), sem `gi`.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from dataclasses import dataclass
from typing import Callable

from . import rules
from .rules import PairingRequest
from .transport import ErrorCallback, RawAdapterState, RawDeviceState, ReplyCallback, TransportError

try:
    import dbus
    import dbus.bus
    import dbus.exceptions
    import dbus.mainloop.glib
    import dbus.service
except Exception:  # pragma: no cover - degradacao limpa quando python3-dbus ausente
    dbus = None

LOG = logging.getLogger("fastpad.bluetooth.dbus")

BLUEZ_BUS_NAME = "org.bluez"
BLUEZ_ROOT_PATH = "/org/bluez"
DBUS_BUS_NAME = "org.freedesktop.DBus"
DBUS_OBJ_MANAGER_IFACE = "org.freedesktop.DBus.ObjectManager"
DBUS_PROPERTIES_IFACE = "org.freedesktop.DBus.Properties"
ADAPTER_IFACE = "org.bluez.Adapter1"
DEVICE_IFACE = "org.bluez.Device1"
BATTERY_IFACE = "org.bluez.Battery1"
AGENT_MANAGER_IFACE = "org.bluez.AgentManager1"
AGENT_IFACE = "org.bluez.Agent1"
AGENT_CAPABILITY = "KeyboardDisplay"
NO_REPLY = "org.freedesktop.DBus.Error.NoReply"
# O padrão do D-Bus (25 s) vence enquanto o usuário ainda digita o código com o controle.
PAIR_TIMEOUT_S = 120.0


def _load_libglib():
    try:
        lib = ctypes.CDLL("libglib-2.0.so.0")
        lib.g_main_context_iteration.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.g_main_context_iteration.restype = ctypes.c_int
        lib.g_main_context_wakeup.argtypes = [ctypes.c_void_p]
        lib.g_main_context_wakeup.restype = None
        return lib
    except OSError:  # pragma: no cover
        return None


def _to_transport_error(exc: BaseException) -> TransportError:
    if dbus is not None and isinstance(exc, dbus.exceptions.DBusException):
        name = exc.get_dbus_name() or "org.bluez.Error.Failed"
        msg = exc.get_dbus_message() or str(exc)
        return TransportError(str(name), str(msg))
    return TransportError("org.bluez.Error.Failed", str(exc))


def _py_bool(value, default: bool = False) -> bool:
    return bool(value) if value is not None else default


def _py_str(value, default: str = "") -> str:
    return str(value) if value is not None else default


def _py_int(value) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@dataclass
class _PendingReply:
    request_id: int
    device_path: str
    expect: str | None
    reply_cb: Callable[..., None]
    error_cb: Callable[[Exception], None]


if dbus is not None:

    class _BluezRejectedError(dbus.exceptions.DBusException):
        _dbus_error_name = "org.bluez.Error.Rejected"

    class _BluezCanceledError(dbus.exceptions.DBusException):
        _dbus_error_name = "org.bluez.Error.Canceled"

    class _FastPadBluezAgent(dbus.service.Object):
        """Agente `org.bluez.Agent1` registrado apenas para a sessão aberta do `BluetoothService`."""

        SUPPORTS_MULTIPLE_CONNECTIONS = True

        def __init__(self, conn, object_path: str, owner: BluezDbusTransport):
            super().__init__(conn, object_path)
            self._owner = owner

        @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
        def Release(self):
            self._owner._handle_agent_cancel()

        @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
        def Cancel(self):
            self._owner._handle_agent_cancel()

        @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
        def AuthorizeService(self, device, uuid):
            if not self._owner._can_authorize_service(str(device), str(uuid)):
                raise _BluezRejectedError("service-not-authorized")

        @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
        def DisplayPinCode(self, device, pincode):
            self._owner._handle_display_request(str(device), "pin", str(pincode), entered=0)

        @dbus.service.method(AGENT_IFACE, in_signature="ouq", out_signature="")
        def DisplayPasskey(self, device, passkey, entered):
            self._owner._handle_display_request(
                str(device), "passkey", f"{int(passkey):06d}", entered=int(entered)
            )

        @dbus.service.method(
            AGENT_IFACE,
            in_signature="ou",
            out_signature="",
            async_callbacks=("reply_cb", "error_cb"),
        )
        def RequestConfirmation(self, device, passkey, reply_cb, error_cb):
            self._owner._handle_interactive_request(
                str(device),
                mode="confirm",
                secret_kind="passkey",
                code=f"{int(passkey):06d}",
                expect=None,
                reply_cb=reply_cb,
                error_cb=error_cb,
            )

        @dbus.service.method(
            AGENT_IFACE,
            in_signature="o",
            out_signature="",
            async_callbacks=("reply_cb", "error_cb"),
        )
        def RequestAuthorization(self, device, reply_cb, error_cb):
            self._owner._handle_interactive_request(
                str(device),
                mode="confirm",
                secret_kind=None,
                code="",
                expect=None,
                reply_cb=reply_cb,
                error_cb=error_cb,
            )

        @dbus.service.method(
            AGENT_IFACE,
            in_signature="o",
            out_signature="s",
            async_callbacks=("reply_cb", "error_cb"),
        )
        def RequestPinCode(self, device, reply_cb, error_cb):
            self._owner._handle_interactive_request(
                str(device),
                mode="input_secret",
                secret_kind="pin",
                code="",
                expect="pin",
                reply_cb=reply_cb,
                error_cb=error_cb,
            )

        @dbus.service.method(
            AGENT_IFACE,
            in_signature="o",
            out_signature="u",
            async_callbacks=("reply_cb", "error_cb"),
        )
        def RequestPasskey(self, device, reply_cb, error_cb):
            self._owner._handle_interactive_request(
                str(device),
                mode="input_secret",
                secret_kind="passkey",
                code="",
                expect="passkey",
                reply_cb=reply_cb,
                error_cb=error_cb,
            )


class BluezDbusTransport:
    """Implementação do `BluetoothTransport` falando direto com `org.bluez` via D-Bus."""

    def __init__(
        self,
        *,
        bus_address: str | None = None,
        external_glib_loop: bool = False,
        dbus_module=None,
        pair_timeout_s: float = PAIR_TIMEOUT_S,
    ):
        self._pair_timeout_s = pair_timeout_s
        self._bus_address = bus_address
        self._external_glib_loop = external_glib_loop
        self._dbus = dbus if dbus_module is None else dbus_module
        self._lock = threading.RLock()
        self._conn = None
        self._mainloop = None
        self._glib = None
        self._loop_thread: threading.Thread | None = None
        self._stop_loop = False
        self._closed = False
        self._agent = None
        self._agent_registered = False
        self._agent_path = f"/io/github/fastpad/bluetooth/agent_{id(self):x}"
        self._objects: dict[str, dict[str, dict]] = {}
        self._on_state_changed: Callable[[], None] = lambda: None
        self._on_pairing_request: Callable[[PairingRequest | None], None] = lambda _req: None
        self._is_user_initiated: Callable[[str], bool] = lambda _path: False
        self._next_request_id = 1
        self._active_request: PairingRequest | None = None
        self._pending_reply: _PendingReply | None = None
        self._signal_matches: list = []

    def start(
        self,
        *,
        on_state_changed: Callable[[], None],
        on_pairing_request: Callable[[PairingRequest | None], None],
        is_user_initiated: Callable[[str], bool],
    ) -> None:
        if self._dbus is None:
            raise TransportError("org.freedesktop.DBus.Error.ServiceUnknown", "dbus-unavailable")
        self._on_state_changed = on_state_changed
        self._on_pairing_request = on_pairing_request
        self._is_user_initiated = is_user_initiated
        self._closed = False

        try:
            self._dbus.mainloop.glib.threads_init()
            self._mainloop = self._dbus.mainloop.glib.DBusGMainLoop(set_as_default=False)
            target = self._bus_address if self._bus_address else self._dbus.bus.BUS_SYSTEM
            self._conn = self._dbus.bus.BusConnection(target, mainloop=self._mainloop)
        except Exception as exc:
            self._cleanup_connection()
            raise _to_transport_error(exc) from exc

        try:
            self._subscribe_signals()
            self._load_managed_objects()
            self._register_agent()
        except Exception as exc:
            self._cleanup_connection()
            raise _to_transport_error(exc) from exc

        if not self._external_glib_loop:
            self._start_internal_loop()

    def _start_internal_loop(self) -> None:
        self._glib = _load_libglib()
        if self._glib is None:
            return
        self._stop_loop = False
        self._loop_thread = threading.Thread(
            target=self._run_internal_loop, name="fastpad-bluez-dbus", daemon=True
        )
        self._loop_thread.start()

    def _run_internal_loop(self) -> None:
        glib = self._glib
        if glib is None:
            return
        while not self._stop_loop:
            glib.g_main_context_iteration(None, 1)

    def _subscribe_signals(self) -> None:
        conn = self._conn
        self._signal_matches.append(
            conn.add_signal_receiver(
                self._on_interfaces_added,
                signal_name="InterfacesAdded",
                dbus_interface=DBUS_OBJ_MANAGER_IFACE,
                bus_name=BLUEZ_BUS_NAME,
            )
        )
        self._signal_matches.append(
            conn.add_signal_receiver(
                self._on_interfaces_removed,
                signal_name="InterfacesRemoved",
                dbus_interface=DBUS_OBJ_MANAGER_IFACE,
                bus_name=BLUEZ_BUS_NAME,
            )
        )
        self._signal_matches.append(
            conn.add_signal_receiver(
                self._on_properties_changed,
                signal_name="PropertiesChanged",
                dbus_interface=DBUS_PROPERTIES_IFACE,
                bus_name=BLUEZ_BUS_NAME,
                path_keyword="object_path",
            )
        )
        self._signal_matches.append(
            conn.add_signal_receiver(
                self._on_name_owner_changed,
                signal_name="NameOwnerChanged",
                dbus_interface=DBUS_BUS_NAME,
                bus_name=DBUS_BUS_NAME,
                arg0=BLUEZ_BUS_NAME,
            )
        )

    def _load_managed_objects(self) -> None:
        proxy = self._conn.get_object(BLUEZ_BUS_NAME, "/", follow_name_owner_changes=True)
        manager = self._dbus.Interface(proxy, DBUS_OBJ_MANAGER_IFACE)
        managed = manager.GetManagedObjects()
        with self._lock:
            self._objects = {
                str(path): {
                    str(iface): {str(k): v for k, v in dict(props).items()}
                    for iface, props in dict(ifaces).items()
                }
                for path, ifaces in dict(managed).items()
            }

    def _register_agent(self) -> None:
        """Também depois que o BlueZ reinicia: o processo novo não conhece o agente."""
        if self._agent is None:
            self._agent = _FastPadBluezAgent(self._conn, self._agent_path, self)
        try:
            proxy = self._conn.get_object(BLUEZ_BUS_NAME, BLUEZ_ROOT_PATH)
            manager = self._dbus.Interface(proxy, AGENT_MANAGER_IFACE)
            manager.RegisterAgent(self._dbus.ObjectPath(self._agent_path), AGENT_CAPABILITY)
            self._agent_registered = True
        except Exception:
            # Se AgentManager1 não estiver disponível (ex.: serviço parcial), segue com leitura/comandos.
            LOG.warning("BLUETOOTH could not register Agent1 on org.bluez", exc_info=True)
            self._agent_registered = False

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            pending, self._pending_reply = self._pending_reply, None
            self._active_request = None
        if pending is not None and dbus is not None:
            try:
                pending.error_cb(_BluezCanceledError("pairing-canceled"))
            except Exception:
                pass
        self._cleanup_connection()

    def _cleanup_connection(self) -> None:
        conn, self._conn = self._conn, None
        agent, self._agent = self._agent, None
        registered, self._agent_registered = self._agent_registered, False
        matches, self._signal_matches = self._signal_matches, []

        if conn is not None and registered and self._dbus is not None:
            try:
                proxy = conn.get_object(BLUEZ_BUS_NAME, BLUEZ_ROOT_PATH)
                manager = self._dbus.Interface(proxy, AGENT_MANAGER_IFACE)
                manager.UnregisterAgent(self._dbus.ObjectPath(self._agent_path))
            except Exception:
                pass
        if agent is not None:
            try:
                agent.remove_from_connection()
            except Exception:
                pass
        for match in matches:
            try:
                match.remove()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

        self._stop_loop = True
        loop_thread, self._loop_thread = self._loop_thread, None
        glib, self._glib = self._glib, None
        if glib is not None:
            try:
                glib.g_main_context_wakeup(None)
            except Exception:
                pass
        if loop_thread is not None and loop_thread is not threading.current_thread():
            loop_thread.join(timeout=2.0)

    # --- estado cacheado a partir do ObjectManager + sinais ----------------------------------------
    def get_state(self) -> tuple[RawAdapterState | None, tuple[RawDeviceState, ...]]:
        with self._lock:
            snapshot_objects = {
                path: {iface: dict(props) for iface, props in ifaces.items()}
                for path, ifaces in self._objects.items()
            }
        adapters: list[RawAdapterState] = []
        for path in sorted(snapshot_objects):
            ifaces = snapshot_objects[path]
            if ADAPTER_IFACE not in ifaces:
                continue
            props = ifaces[ADAPTER_IFACE]
            adapters.append(
                RawAdapterState(
                    path=path,
                    address=rules.normalize_address(_py_str(props.get("Address"))),
                    name=_py_str(props.get("Alias")) or _py_str(props.get("Name")) or path.rsplit("/", 1)[-1],
                    powered=_py_bool(props.get("Powered")),
                    discovering=_py_bool(props.get("Discovering")),
                )
            )
        # Prefere adaptador ligado se houver mais de um; caso contrário, o primeiro (`hci0`).
        adapter = next((a for a in adapters if a.powered), adapters[0] if adapters else None)
        if adapter is None:
            return None, ()

        devices: list[RawDeviceState] = []
        for path in sorted(snapshot_objects):
            ifaces = snapshot_objects[path]
            if DEVICE_IFACE not in ifaces:
                continue
            props = ifaces[DEVICE_IFACE]
            dev_adapter = _py_str(props.get("Adapter"))
            if dev_adapter and dev_adapter != adapter.path:
                continue
            batt_props = ifaces.get(BATTERY_IFACE, {})
            raw_uuids = props.get("UUIDs") or ()
            devices.append(
                RawDeviceState(
                    path=path,
                    adapter_path=dev_adapter or adapter.path,
                    address=_py_str(props.get("Address")),
                    name=_py_str(props.get("Name")),
                    alias=_py_str(props.get("Alias")),
                    icon=_py_str(props.get("Icon")),
                    device_class=_py_int(props.get("Class")),
                    appearance=_py_int(props.get("Appearance")),
                    uuids=tuple(str(item) for item in raw_uuids),
                    paired=_py_bool(props.get("Paired")),
                    trusted=_py_bool(props.get("Trusted")),
                    connected=_py_bool(props.get("Connected")),
                    rssi=_py_int(props.get("RSSI")),
                    battery_percent=_py_int(batt_props.get("Percentage")),
                )
            )
        return adapter, tuple(devices)

    def _on_interfaces_added(self, object_path, interfaces_and_properties) -> None:
        if self._closed:
            return
        path = str(object_path)
        with self._lock:
            entry = self._objects.setdefault(path, {})
            for iface, props in dict(interfaces_and_properties).items():
                entry[str(iface)] = {str(k): v for k, v in dict(props).items()}
        self._on_state_changed()

    def _on_interfaces_removed(self, object_path, interfaces) -> None:
        if self._closed:
            return
        path = str(object_path)
        clear_request = False
        with self._lock:
            entry = self._objects.get(path)
            if entry is not None:
                for iface in interfaces:
                    entry.pop(str(iface), None)
                if not entry:
                    self._objects.pop(path, None)
            if DEVICE_IFACE in {str(i) for i in interfaces}:
                if self._active_request is not None and self._active_request.device_path == path:
                    self._active_request = None
                    self._pending_reply = None
                    clear_request = True
        if clear_request:
            self._on_pairing_request(None)
        self._on_state_changed()

    def _on_properties_changed(
        self, interface_name, changed_properties, invalidated_properties, object_path=None
    ) -> None:
        if self._closed or object_path is None:
            return
        path = str(object_path)
        iface = str(interface_name)
        if iface not in (ADAPTER_IFACE, DEVICE_IFACE, BATTERY_IFACE):
            return
        with self._lock:
            props = self._objects.setdefault(path, {}).setdefault(iface, {})
            for key, value in dict(changed_properties).items():
                props[str(key)] = value
            for key in invalidated_properties or ():
                props.pop(str(key), None)
        self._on_state_changed()

    def _on_name_owner_changed(self, name, _old_owner, new_owner) -> None:
        if self._closed or str(name) != BLUEZ_BUS_NAME:
            return
        if not str(new_owner or ""):
            with self._lock:
                self._objects.clear()
                self._active_request = None
                self._pending_reply = None
            self._on_pairing_request(None)
            self._on_state_changed()
            return
        try:
            self._load_managed_objects()
        except Exception:
            LOG.debug("BLUETOOTH failed to reload managed objects after BlueZ restart", exc_info=True)
        self._register_agent()
        self._on_state_changed()

    # --- comandos assíncronos D-Bus ----------------------------------------------------------------
    def _require_conn(self, error: ErrorCallback):
        conn = self._conn
        if self._closed or conn is None or self._dbus is None:
            error(TransportError("org.freedesktop.DBus.Error.Disconnected", "not-connected"))
            return None
        return conn

    def _set_property(
        self,
        object_path: str,
        iface_name: str,
        prop_name: str,
        variant_value,
        reply: ReplyCallback,
        error: ErrorCallback,
    ) -> None:
        conn = self._require_conn(error)
        if conn is None:
            return
        try:
            proxy = conn.get_object(BLUEZ_BUS_NAME, object_path)
            props = self._dbus.Interface(proxy, DBUS_PROPERTIES_IFACE)
            props.Set(
                iface_name,
                prop_name,
                variant_value,
                reply_handler=lambda: reply(),
                error_handler=lambda exc: error(_to_transport_error(exc)),
            )
        except Exception as exc:
            error(_to_transport_error(exc))

    def _call_method(
        self,
        object_path: str,
        iface_name: str,
        method_name: str,
        args: tuple,
        reply: ReplyCallback,
        error: ErrorCallback,
        timeout: float | None = None,
    ) -> None:
        conn = self._require_conn(error)
        if conn is None:
            return
        try:
            proxy = conn.get_object(BLUEZ_BUS_NAME, object_path)
            iface = self._dbus.Interface(proxy, iface_name)
            method = getattr(iface, method_name)
            method(
                *args,
                **({} if timeout is None else {"timeout": timeout}),
                reply_handler=lambda *_res: reply(),
                error_handler=lambda exc: error(_to_transport_error(exc)),
            )
        except Exception as exc:
            error(_to_transport_error(exc))

    def set_powered(
        self, adapter_path: str, powered: bool, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        if self._dbus is None:
            error(TransportError("org.freedesktop.DBus.Error.ServiceUnknown", "dbus-unavailable"))
            return
        self._set_property(
            adapter_path, ADAPTER_IFACE, "Powered", self._dbus.Boolean(bool(powered)), reply, error
        )

    def start_discovery(
        self, adapter_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        conn = self._require_conn(error)
        if conn is None:
            return
        filter_dict = self._dbus.Dictionary(
            {"Transport": self._dbus.String("auto")}, signature="sv"
        )
        # Define transporte dual (BR/EDR + LE) antes de iniciar; se SetDiscoveryFilter não for
        # suportado pelo adaptador, segue para StartDiscovery mesmo assim.
        self._call_method(
            adapter_path,
            ADAPTER_IFACE,
            "SetDiscoveryFilter",
            (filter_dict,),
            reply=lambda: self._call_method(
                adapter_path, ADAPTER_IFACE, "StartDiscovery", (), reply, error
            ),
            error=lambda _err: self._call_method(
                adapter_path, ADAPTER_IFACE, "StartDiscovery", (), reply, error
            ),
        )

    def stop_discovery(
        self, adapter_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self._call_method(adapter_path, ADAPTER_IFACE, "StopDiscovery", (), reply, error)

    def pair(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None:
        def _done():
            self._clear_request_for_device(device_path)
            reply()

        def _failed(err: TransportError):
            self._clear_request_for_device(device_path)
            if err.error_name == NO_REPLY:      # o BlueZ ainda espera: sem isto, o próximo Pair() daria "em andamento"
                self._call_method(device_path, DEVICE_IFACE, "CancelPairing", (), lambda: None, lambda _err: None)
            error(err)

        self._call_method(device_path, DEVICE_IFACE, "Pair", (), _done, _failed, timeout=self._pair_timeout_s)

    def cancel_pairing(
        self, device_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        self._clear_request_for_device(device_path)
        self._call_method(device_path, DEVICE_IFACE, "CancelPairing", (), reply, error)

    def set_trusted(
        self, device_path: str, trusted: bool, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        if self._dbus is None:
            error(TransportError("org.freedesktop.DBus.Error.ServiceUnknown", "dbus-unavailable"))
            return
        self._set_property(
            device_path, DEVICE_IFACE, "Trusted", self._dbus.Boolean(bool(trusted)), reply, error
        )

    def connect(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None:
        self._call_method(device_path, DEVICE_IFACE, "Connect", (), reply, error)

    def disconnect(self, device_path: str, reply: ReplyCallback, error: ErrorCallback) -> None:
        self._call_method(device_path, DEVICE_IFACE, "Disconnect", (), reply, error)

    def remove_device(
        self, adapter_path: str, device_path: str, reply: ReplyCallback, error: ErrorCallback
    ) -> None:
        conn = self._require_conn(error)
        if conn is None:
            return
        self._call_method(
            adapter_path,
            ADAPTER_IFACE,
            "RemoveDevice",
            (self._dbus.ObjectPath(device_path),),
            reply,
            error,
        )

    # --- callbacks internos do Agent1 --------------------------------------------------------------
    def _device_identity(self, device_path: str) -> tuple[str, str]:
        with self._lock:
            props = self._objects.get(device_path, {}).get(DEVICE_IFACE, {})
            raw_addr = _py_str(props.get("Address"))
            raw_name = _py_str(props.get("Name"))
            raw_alias = _py_str(props.get("Alias"))
        address = rules.normalize_address(raw_addr) or rules.extract_address(device_path.replace("_", ":"))
        name = rules.display_name(raw_name, raw_alias, address)
        return address, name or device_path

    def _can_authorize_service(self, device_path: str, uuid_str: str) -> bool:
        with self._lock:
            props = self._objects.get(device_path, {}).get(DEVICE_IFACE, {})
            trusted = _py_bool(props.get("Trusted"))
        user_initiated = bool(self._is_user_initiated(device_path))
        return rules.can_auto_authorize_service(
            uuid_str, trusted=trusted, user_initiated=user_initiated
        )

    def _clear_request_for_device(self, device_path: str) -> None:
        notify = False
        with self._lock:
            if self._active_request is not None and self._active_request.device_path == device_path:
                self._active_request = None
                self._pending_reply = None
                notify = True
        if notify:
            self._on_pairing_request(None)

    def _handle_agent_cancel(self) -> None:
        with self._lock:
            had_active = self._active_request is not None
            self._active_request = None
            self._pending_reply = None
        if had_active:
            self._on_pairing_request(None)

    def _handle_display_request(
        self, device_path: str, secret_kind: rules.SecretKind, code: str, entered: int
    ) -> None:
        address, dev_name = self._device_identity(device_path)
        with self._lock:
            if (
                self._active_request is not None
                and self._active_request.mode == "display_only"
                and self._active_request.device_path == device_path
            ):
                req_id = self._active_request.request_id
            else:
                req_id = self._next_request_id
                self._next_request_id += 1
            request = PairingRequest(
                request_id=req_id,
                device_path=device_path,
                address=address,
                device_name=dev_name,
                mode="display_only",
                secret_kind=secret_kind,
                code=code,
                entered=entered,
            )
            self._active_request = request
            self._pending_reply = None
        self._on_pairing_request(request)

    def _handle_interactive_request(
        self,
        device_path: str,
        *,
        mode: rules.PairingMode,
        secret_kind: rules.SecretKind | None,
        code: str,
        expect: str | None,
        reply_cb: Callable[..., None],
        error_cb: Callable[[Exception], None],
    ) -> None:
        address, dev_name = self._device_identity(device_path)
        with self._lock:
            old_pending = self._pending_reply
            req_id = self._next_request_id
            self._next_request_id += 1
            request = PairingRequest(
                request_id=req_id,
                device_path=device_path,
                address=address,
                device_name=dev_name,
                mode=mode,
                secret_kind=secret_kind,
                code=code,
                entered=0,
            )
            self._active_request = request
            self._pending_reply = _PendingReply(
                request_id=req_id,
                device_path=device_path,
                expect=expect,
                reply_cb=reply_cb,
                error_cb=error_cb,
            )
        if old_pending is not None and dbus is not None:
            try:
                old_pending.error_cb(_BluezCanceledError("pairing-canceled"))
            except Exception:
                pass
        self._on_pairing_request(request)

    def respond_pairing(self, request_id: int, *, accepted: bool, secret: str = "") -> None:
        with self._lock:
            pending = self._pending_reply
            active = self._active_request
            if active is not None and active.request_id == request_id:
                self._active_request = None
            if pending is None or pending.request_id != request_id:
                return
            self._pending_reply = None

        if dbus is None:
            return
        if not accepted:
            pending.error_cb(_BluezRejectedError("pairing-rejected"))
            return
        if pending.expect == "pin":
            clean = secret.strip()
            if not clean:
                pending.error_cb(_BluezRejectedError("pairing-rejected"))
                return
            pending.reply_cb(self._dbus.String(clean))
            return
        if pending.expect == "passkey":
            clean = secret.strip()
            try:
                value = int(clean)
            except ValueError:
                pending.error_cb(_BluezRejectedError("pairing-rejected"))
                return
            if not (0 <= value <= 999999):
                pending.error_cb(_BluezRejectedError("pairing-rejected"))
                return
            pending.reply_cb(self._dbus.UInt32(value))
            return
        pending.reply_cb()
