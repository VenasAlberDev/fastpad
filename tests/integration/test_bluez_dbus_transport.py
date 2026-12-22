"""Teste de integração real do `BluezDbusTransport` contra um `dbus-daemon` privado e isolado.

Sobe um `dbus-daemon` temporário em socket Unix privado e um processo filho separado que exporta
`org.bluez` (`ObjectManager`, `Adapter1`, `Device1`, `Battery1` e `AgentManager1`), validando IPC
D-Bus real, sinais assíncronos e os fluxos do `org.bluez.Agent1` sem jamais tocar no barramento de
sistema nem no Bluetooth real do computador.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

dbus = pytest.importorskip("dbus")

from devices.bluetooth.bluez_dbus import BluezDbusTransport  # noqa: E402
from devices.bluetooth.service import BluetoothService  # noqa: E402

pytestmark = pytest.mark.skipif(
    shutil.which("dbus-daemon") is None, reason="dbus-daemon ausente no sistema"
)

MOCK_BLUEZ_SERVER = textwrap.dedent(
    """
    import ctypes
    import sys
    import dbus
    import dbus.bus
    import dbus.exceptions
    import dbus.mainloop.glib
    import dbus.service

    BUS_ADDR = sys.argv[1]
    BLUEZ = "org.bluez"
    OBJ_MGR = "org.freedesktop.DBus.ObjectManager"
    PROPS = "org.freedesktop.DBus.Properties"
    ADAPTER = "org.bluez.Adapter1"
    DEVICE = "org.bluez.Device1"
    BATTERY = "org.bluez.Battery1"
    AGENT_MGR = "org.bluez.AgentManager1"
    AGENT = "org.bluez.Agent1"
    CTRL = "io.github.fastpad.MockBluezControl"

    ADAPTER_PATH = "/org/bluez/hci0"
    PAD_PATH = "/org/bluez/hci0/dev_0A_1B_2C_3D_4E_5F"
    HEADSET_PATH = "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_10"
    KBD_PATH = "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01"


    class AuthFailed(dbus.exceptions.DBusException):
        _dbus_error_name = "org.bluez.Error.AuthenticationFailed"


    class Failed(dbus.exceptions.DBusException):
        _dbus_error_name = "org.bluez.Error.Failed"


    dbus.mainloop.glib.threads_init()
    ml = dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    conn = dbus.bus.BusConnection(BUS_ADDR, mainloop=ml)
    bus_name = dbus.service.BusName(BLUEZ, conn)

    state = {
        ADAPTER_PATH: {
            ADAPTER: {
                "Address": dbus.String("AA:BB:CC:DD:EE:00"),
                "Name": dbus.String("mint-host"),
                "Alias": dbus.String("Mint BT"),
                "Powered": dbus.Boolean(False),
                "Discovering": dbus.Boolean(False),
            }
        },
        PAD_PATH: {
            DEVICE: {
                "Adapter": dbus.ObjectPath(ADAPTER_PATH),
                "Address": dbus.String("0A:1B:2C:3D:4E:5F"),
                "Name": dbus.String("Wireless Controller"),
                "Alias": dbus.String("Wireless Controller"),
                "Icon": dbus.String("input-gaming"),
                "Class": dbus.UInt32(0x002508),
                "UUIDs": dbus.Array(["00001124-0000-1000-8000-00805f9b34fb"], signature="s"),
                "Paired": dbus.Boolean(False),
                "Trusted": dbus.Boolean(False),
                "Connected": dbus.Boolean(False),
                "RSSI": dbus.Int16(-48),
            }
        },
        HEADSET_PATH: {
            DEVICE: {
                "Adapter": dbus.ObjectPath(ADAPTER_PATH),
                "Address": dbus.String("AA:BB:CC:DD:EE:10"),
                "Name": dbus.String("QCY Headset"),
                "Alias": dbus.String("QCY Headset"),
                "Icon": dbus.String("audio-headset"),
                "UUIDs": dbus.Array(["0000110b-0000-1000-8000-00805f9b34fb"], signature="s"),
                "Paired": dbus.Boolean(False),
                "Trusted": dbus.Boolean(False),
                "Connected": dbus.Boolean(False),
            },
            BATTERY: {
                "Percentage": dbus.Byte(85),
            },
        },
        KBD_PATH: {
            DEVICE: {
                "Adapter": dbus.ObjectPath(ADAPTER_PATH),
                "Address": dbus.String("AA:BB:CC:DD:EE:01"),
                "Name": dbus.String("BT Keyboard"),
                "Alias": dbus.String("BT Keyboard"),
                "Icon": dbus.String("input-keyboard"),
                "Paired": dbus.Boolean(False),
                "Trusted": dbus.Boolean(False),
                "Connected": dbus.Boolean(False),
            }
        },
    }

    registered_agent = {"sender": None, "path": None}
    pair_modes = {
        PAD_PATH: "pin",
        HEADSET_PATH: "confirm",
        KBD_PATH: "display",
    }
    objects = {}


    class RootObject(dbus.service.Object):
        @dbus.service.method(OBJ_MGR, in_signature="", out_signature="a{oa{sa{sv}}}")
        def GetManagedObjects(self):
            return dbus.Dictionary(
                {
                    dbus.ObjectPath(p): dbus.Dictionary(
                        {
                            iface: dbus.Dictionary(props, signature="sv")
                            for iface, props in ifaces.items()
                        },
                        signature="sa{sv}",
                    )
                    for p, ifaces in state.items()
                },
                signature="oa{sa{sv}}",
            )

        @dbus.service.signal(OBJ_MGR, signature="oa{sa{sv}}")
        def InterfacesAdded(self, object_path, interfaces):
            pass

        @dbus.service.signal(OBJ_MGR, signature="oas")
        def InterfacesRemoved(self, object_path, interfaces):
            pass


    root = RootObject(conn, "/")


    class BluezManager(dbus.service.Object):
        @dbus.service.method(AGENT_MGR, in_signature="os", out_signature="", sender_keyword="sender")
        def RegisterAgent(self, agent_path, capability, sender=None):
            registered_agent["sender"] = sender
            registered_agent["path"] = str(agent_path)

        @dbus.service.method(AGENT_MGR, in_signature="o", out_signature="", sender_keyword="sender")
        def UnregisterAgent(self, agent_path, sender=None):
            if registered_agent["path"] == str(agent_path):
                registered_agent["sender"] = None
                registered_agent["path"] = None

        @dbus.service.method(CTRL, in_signature="os", out_signature="b")
        def TestAuthorize(self, dev_path, uuid):
            if not registered_agent["sender"]:
                return False
            proxy = conn.get_object(registered_agent["sender"], registered_agent["path"])
            agent = dbus.Interface(proxy, AGENT)
            try:
                agent.AuthorizeService(dbus.ObjectPath(dev_path), uuid)
                return True
            except dbus.exceptions.DBusException:
                return False

        @dbus.service.method(CTRL, in_signature="", out_signature="")
        def Restart(self):
            # Como o bluetoothd reiniciado: solta o nome, esquece o agente e volta.
            conn.release_name(BLUEZ)
            registered_agent["sender"] = registered_agent["path"] = None
            conn.request_name(BLUEZ)

        @dbus.service.method(CTRL, in_signature="oy", out_signature="")
        def UpdateBattery(self, dev_path, pct):
            dev_path = str(dev_path)
            state[dev_path].setdefault(BATTERY, {})["Percentage"] = dbus.Byte(pct)
            objects[dev_path].PropertiesChanged(
                BATTERY,
                dbus.Dictionary({"Percentage": dbus.Byte(pct)}, signature="sv"),
                dbus.Array([], signature="s"),
            )


    mgr = BluezManager(conn, "/org/bluez")


    class AdapterObj(dbus.service.Object):
        @dbus.service.signal(PROPS, signature="sa{sv}as")
        def PropertiesChanged(self, iface, changed, invalidated):
            pass

        @dbus.service.method(PROPS, in_signature="ssv", out_signature="")
        def Set(self, iface, prop, value):
            state[ADAPTER_PATH][iface][prop] = value
            self.PropertiesChanged(
                iface,
                dbus.Dictionary({prop: value}, signature="sv"),
                dbus.Array([], signature="s"),
            )

        @dbus.service.method(ADAPTER, in_signature="a{sv}", out_signature="")
        def SetDiscoveryFilter(self, _flt):
            pass

        @dbus.service.method(ADAPTER, in_signature="", out_signature="")
        def StartDiscovery(self):
            if not bool(state[ADAPTER_PATH][ADAPTER]["Powered"]):
                raise Failed("Not powered")
            self.Set(ADAPTER, "Discovering", dbus.Boolean(True))

        @dbus.service.method(ADAPTER, in_signature="", out_signature="")
        def StopDiscovery(self):
            self.Set(ADAPTER, "Discovering", dbus.Boolean(False))

        @dbus.service.method(ADAPTER, in_signature="o", out_signature="")
        def RemoveDevice(self, dev_path):
            p = str(dev_path)
            if p in state:
                ifaces = list(state[p].keys())
                state.pop(p, None)
                obj = objects.pop(p, None)
                if obj is not None:
                    obj.remove_from_connection()
                root.InterfacesRemoved(dbus.ObjectPath(p), dbus.Array(ifaces, signature="s"))


    objects[ADAPTER_PATH] = AdapterObj(conn, ADAPTER_PATH)


    class DeviceObj(dbus.service.Object):
        def __init__(self, path):
            super().__init__(conn, path)
            self._path = path

        @dbus.service.signal(PROPS, signature="sa{sv}as")
        def PropertiesChanged(self, iface, changed, invalidated):
            pass

        @dbus.service.method(PROPS, in_signature="ssv", out_signature="")
        def Set(self, iface, prop, value):
            state[self._path][iface][prop] = value
            self.PropertiesChanged(
                iface,
                dbus.Dictionary({prop: value}, signature="sv"),
                dbus.Array([], signature="s"),
            )

        @dbus.service.method(
            DEVICE,
            in_signature="",
            out_signature="",
            async_callbacks=("reply_cb", "error_cb"),
        )
        def Pair(self, reply_cb, error_cb):
            mode = pair_modes.get(self._path, "just_works")
            sender, agent_path = registered_agent["sender"], registered_agent["path"]
            if not sender or not agent_path or mode == "just_works":
                self.Set(DEVICE, "Paired", dbus.Boolean(True))
                reply_cb()
                return
            proxy = conn.get_object(sender, agent_path)
            agent = dbus.Interface(proxy, AGENT)
            if mode == "pin":
                def _got_pin(pin):
                    if str(pin) == "1234":
                        self.Set(DEVICE, "Paired", dbus.Boolean(True))
                        reply_cb()
                    else:
                        error_cb(AuthFailed("PIN rejected"))

                agent.RequestPinCode(
                    dbus.ObjectPath(self._path),
                    reply_handler=_got_pin,
                    error_handler=lambda exc: error_cb(AuthFailed(str(exc))),
                )
            elif mode == "confirm":
                def _confirmed():
                    self.Set(DEVICE, "Paired", dbus.Boolean(True))
                    reply_cb()

                agent.RequestConfirmation(
                    dbus.ObjectPath(self._path),
                    dbus.UInt32(654321),
                    reply_handler=_confirmed,
                    error_handler=lambda exc: error_cb(AuthFailed(str(exc))),
                )
            elif mode == "display":
                agent.DisplayPinCode(dbus.ObjectPath(self._path), dbus.String("778899"))
                self.Set(DEVICE, "Paired", dbus.Boolean(True))
                reply_cb()

        @dbus.service.method(DEVICE, in_signature="", out_signature="")
        def CancelPairing(self):
            objects[ADAPTER_PATH].Set(ADAPTER, "Alias", dbus.String("pareamento cancelado"))

        @dbus.service.method(DEVICE, in_signature="", out_signature="")
        def Connect(self):
            self.Set(DEVICE, "Connected", dbus.Boolean(True))

        @dbus.service.method(DEVICE, in_signature="", out_signature="")
        def Disconnect(self):
            self.Set(DEVICE, "Connected", dbus.Boolean(False))


    for dev_p in (PAD_PATH, HEADSET_PATH, KBD_PATH):
        objects[dev_p] = DeviceObj(dev_p)

    print("READY", flush=True)
    glib = ctypes.CDLL("libglib-2.0.so.0")
    glib.g_main_context_iteration.argtypes = [ctypes.c_void_p, ctypes.c_int]
    while True:
        glib.g_main_context_iteration(None, 1)
    """
)


def _wait_until(predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    assert predicate()


@pytest.fixture
def isolated_bluez_bus(tmp_path):
    sock_path = tmp_path / "bus.sock"
    conf_path = tmp_path / "bus.conf"
    conf_path.write_text(
        textwrap.dedent(
            f"""\
            <!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
             "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
            <busconfig>
              <type>custom</type>
              <listen>unix:path={sock_path}</listen>
              <policy context="default">
                <allow send_destination="*"/>
                <allow receive_sender="*"/>
                <allow own="*"/>
              </policy>
            </busconfig>
            """
        ),
        encoding="utf-8",
    )
    daemon = subprocess.Popen(
        ["dbus-daemon", f"--config-file={conf_path}", "--nofork", "--print-address=1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert daemon.stdout is not None
        bus_address = daemon.stdout.readline().strip()
        assert bus_address.startswith("unix:")

        server_script = tmp_path / "mock_bluez.py"
        server_script.write_text(MOCK_BLUEZ_SERVER, encoding="utf-8")
        server = subprocess.Popen(
            [sys.executable, str(server_script), bus_address],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            assert server.stdout is not None
            ready = server.stdout.readline().strip()
            assert ready == "READY", server.stderr.read() if server.stderr else ""
            yield bus_address
        finally:
            server.terminate()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()
    finally:
        daemon.terminate()
        try:
            daemon.wait(timeout=3)
        except subprocess.TimeoutExpired:
            daemon.kill()


def test_fluxo_completo_dbus_real_adaptador_agent1_bateria_e_authorize_service(
    isolated_bluez_bus, tmp_path
):
    sys_root = tmp_path / "power_supply"
    sys_root.mkdir()
    rfkill_file = tmp_path / "rfkill_missing"

    transport = BluezDbusTransport(bus_address=isolated_bluez_bus, external_glib_loop=False)
    service = BluetoothService(
        transport,
        sys_root=sys_root,
        rfkill_path=rfkill_file,
        battery_retry_ms=200,
    )
    try:
        snap = service.start()
        assert snap.available is True
        assert snap.adapter is not None and snap.adapter.powered is False
        assert len(snap.devices) == 3

        # 1. Liga adaptador e inicia busca via D-Bus
        service.set_powered(True)
        _wait_until(lambda: service.snapshot.adapter.powered is True)
        service.start_discovery()
        _wait_until(lambda: service.snapshot.adapter.discovering is True)

        # 2. Parear controle com RequestPinCode no Agent1 (pausa busca antes do Pair)
        service.pair_and_connect("0A:1B:2C:3D:4E:5F")
        _wait_until(lambda: service.snapshot.pairing_request is not None)
        req = service.snapshot.pairing_request
        assert req.mode == "input_secret" and req.secret_kind == "pin"
        assert service.snapshot.adapter.discovering is False

        service.respond_pairing(req.request_id, accepted=True, secret="1234")
        _wait_until(
            lambda: next(
                d for d in service.snapshot.devices if d.address == "0A:1B:2C:3D:4E:5F"
            ).connected
        )
        pad = next(d for d in service.snapshot.devices if d.address == "0A:1B:2C:3D:4E:5F")
        assert pad.paired is True and pad.trusted is True and pad.connected is True

        # 3. Parear fone Bluetooth com RequestConfirmation + leitura real de Battery1 (85% -> 92%)
        service.pair_and_connect("AA:BB:CC:DD:EE:10")
        _wait_until(lambda: service.snapshot.pairing_request is not None)
        req = service.snapshot.pairing_request
        assert req.mode == "confirm" and req.code == "654321"
        service.respond_pairing(req.request_id, accepted=True)
        _wait_until(
            lambda: next(
                d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:10"
            ).connected
        )
        headset = next(d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:10")
        assert headset.battery is not None and headset.battery.percent == 85

        # Testa atualização reativa de Battery1 via sinal PropertiesChanged + AuthorizeService no Agent1
        ctrl_conn = dbus.bus.BusConnection(isolated_bluez_bus)
        try:
            ctrl = dbus.Interface(
                ctrl_conn.get_object("org.bluez", "/org/bluez"),
                "io.github.fastpad.MockBluezControl",
            )
            # Perfil HID (1124) num dispositivo Trusted é autorizado; OBEX (1105) é rejeitado!
            assert bool(
                ctrl.TestAuthorize(
                    "/org/bluez/hci0/dev_0A_1B_2C_3D_4E_5F",
                    "00001124-0000-1000-8000-00805f9b34fb",
                )
            ) is True
            assert bool(
                ctrl.TestAuthorize(
                    "/org/bluez/hci0/dev_0A_1B_2C_3D_4E_5F",
                    "00001105-0000-1000-8000-00805f9b34fb",
                )
            ) is False
            # Dispositivo não confiável e não acionado pelo usuário também é rejeitado mesmo para HID
            assert bool(
                ctrl.TestAuthorize(
                    "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01",
                    "00001124-0000-1000-8000-00805f9b34fb",
                )
            ) is False

            ctrl.UpdateBattery("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_10", dbus.Byte(92))
        finally:
            ctrl_conn.close()

        _wait_until(
            lambda: (
                next(d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:10").battery.percent
                == 92
            )
        )

        # 4. Parear teclado Bluetooth com DisplayPinCode (fecha request automaticamente ao concluir)
        service.pair_and_connect("AA:BB:CC:DD:EE:01")
        _wait_until(
            lambda: next(
                d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:01"
            ).connected
        )
        assert service.snapshot.pairing_request is None

        # 5. Desconectar e esquecer via D-Bus (`InterfacesRemoved`)
        service.disconnect("0A:1B:2C:3D:4E:5F")
        _wait_until(
            lambda: not next(
                d for d in service.snapshot.devices if d.address == "0A:1B:2C:3D:4E:5F"
            ).connected
        )
        service.remove_device("0A:1B:2C:3D:4E:5F")
        _wait_until(
            lambda: all(d.address != "0A:1B:2C:3D:4E:5F" for d in service.snapshot.devices)
        )
    finally:
        service.close()


def _start_service(bus, tmp_path, **options):
    transport = BluezDbusTransport(bus_address=bus, external_glib_loop=False, **options)
    service = BluetoothService(transport, sys_root=tmp_path, rfkill_path=tmp_path / "rfkill_missing")
    service.start()
    service.set_powered(True)
    _wait_until(lambda: service.snapshot.adapter.powered is True)
    return service


def test_agente_volta_a_ser_registrado_quando_o_bluez_reinicia(isolated_bluez_bus, tmp_path):
    service = _start_service(isolated_bluez_bus, tmp_path)
    conn = dbus.bus.BusConnection(isolated_bluez_bus)
    try:
        dbus.Interface(conn.get_object("org.bluez", "/org/bluez"), "io.github.fastpad.MockBluezControl").Restart()
        _wait_until(lambda: service.snapshot.adapter is not None)
        service.pair_and_connect("0A:1B:2C:3D:4E:5F")
        _wait_until(lambda: service.snapshot.pairing_request is not None)      # o agente responde ao processo novo
        service.respond_pairing(service.snapshot.pairing_request.request_id, accepted=True, secret="1234")
        _wait_until(lambda: any(d.connected for d in service.snapshot.devices))
    finally:
        conn.close()
        service.close()


def test_pareamento_que_vence_e_cancelado_no_bluez(isolated_bluez_bus, tmp_path):
    service = _start_service(isolated_bluez_bus, tmp_path, pair_timeout_s=0.5)
    try:
        service.pair_and_connect("0A:1B:2C:3D:4E:5F")
        _wait_until(lambda: service.snapshot.pairing_request is not None)
        _wait_until(lambda: service.snapshot.last_error is not None)
        assert service.snapshot.last_error.code == "TIMEOUT" and service.snapshot.pairing_request is None
        _wait_until(lambda: service.snapshot.adapter.name == "pareamento cancelado")
    finally:
        service.close()


def test_pareamento_tem_tempo_para_digitar_o_codigo():
    assert BluezDbusTransport()._pair_timeout_s >= 60
