"""Um controle tem a mesma identidade em todo lugar (monitor, atalho, tecla global, configurador).

Code review da 1.0.0-beta.1: `offer()` calculava a identidade sem o nome do dispositivo. Num controle sem
serial e sem `ID_PATH` (Bluetooth) saía `device:vid:pid:eventN`, e o perfil de botões e o início automático não casavam.
Logs reais: o pyudev 0.24 não tem `Context.device_from_device_file`; a tecla global e `--open-launcher` ficavam sem
as propriedades udev e a identidade caía em `device:unknown:unknown:<nome>`.
Sem janelas nem dispositivos reais: dublês para evdev, pyudev, a janela e a trava.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import evdev
import pytest
import pyudev

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
import monitor_support  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from devices import catalog as device_catalog, identity  # noqa: E402

cl.initialize_runtime_dependencies()

NODE = "/dev/input/event7"
NAME = "Wireless Controller"
BT_ADAPTER_PATH = "pci-0000:00:14.0-usb-0:14:1.0"
# Propriedades como o udev as entrega, `uniq` do evdev -> identidade. As de antes da 1.0.0 não podem mudar; as
# duas regras da 1.0.0 (dongle da 8BitDo e Bluetooth) têm migração (`test_identity_migration.py`).
SAVED_IDENTITIES = {
    "usb-com-serial": ({"ID_SERIAL_SHORT": "5fc368d817e4", "ID_PATH": "pci-0000:00:14.0-usb-0:2:1.0",
                        "ID_SERIAL": "Xbox_Pad_5fc368d817e4", "ID_VENDOR_ID": "045e", "ID_MODEL_ID": "028e"},
                       "", "serial:5fc368d817e4"),
    "usb-sem-serial": ({"ID_SERIAL_SHORT": "noserial", "ID_PATH": "pci-0000:00:14.0-usb-0:2:1.0",
                        "ID_SERIAL": "Generic_Pad"}, "", "path:pci-0000:00:14.0-usb-0:2:1.0"),
    "so-id-serial": ({"ID_SERIAL": "8BitDo_Ultimate_ABC"}, "", "serial:8BitDo_Ultimate_ABC"),
    "sem-porta-nem-serial": ({"ID_VENDOR_ID": "054c", "ID_MODEL_ID": "09cc"}, "", f"device:054c:09cc:{NAME}"),
    "sem-propriedades": ({}, "", f"device:unknown:unknown:{NAME}"),
    "dongle-8bitdo": ({"ID_BUS": "usb", "ID_SERIAL_SHORT": "a1b2c3d4e5f6", "ID_PATH": "pci-0000:00:14.0-usb-0:2:1.0",
                       "ID_VENDOR_ID": "2dc8", "ID_MODEL_ID": "3106"}, "", f"device:2dc8:3106:{NAME}"),
    "bluetooth": ({"ID_BUS": "bluetooth", "ID_PATH": BT_ADAPTER_PATH}, "0A:1B:2C:3D:4E:5F",
                  "bluetooth:0a:1b:2c:3d:4e:5f"),
}


class FakePad:
    name = NAME
    uniq = ""

    def __init__(self, path):
        self.path = path

    def capabilities(self, **_kwargs):
        return {evdev.ecodes.EV_KEY: [evdev.ecodes.BTN_SOUTH]}

    def close(self):
        pass


class FakeContext:
    """Contexto do pyudev 0.24: sem `device_from_device_file`."""


@pytest.fixture(params=SAVED_IDENTITIES, ids=list(SAVED_IDENTITIES))
def pad(request, monkeypatch, tmp_path):
    """Um controle falso visto do mesmo jeito pelo evdev e pelo udev. Devolve (propriedades, identidade)."""
    properties, uniq, identity = SAVED_IDENTITIES[request.param]
    properties = {**properties, "ID_INPUT_JOYSTICK": "1"}
    monkeypatch.setattr(FakePad, "uniq", uniq)
    udev_device = SimpleNamespace(device_node=NODE, properties=properties)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(evdev, "InputDevice", FakePad)
    monkeypatch.setattr(evdev, "list_devices", lambda: [NODE])
    monkeypatch.setattr(pyudev, "Context", FakeContext)
    monkeypatch.setattr(FakeContext, "list_devices", lambda _self, **_k: [udev_device], raising=False)
    monkeypatch.setattr(pyudev, "Devices", SimpleNamespace(from_device_file=lambda _context, _node: udev_device))
    write_config(sample_config())
    return properties, identity


@pytest.fixture
def opened(monkeypatch):
    """Identidade com que cada janela do Launcher foi aberta."""
    identities = []

    class RecordingDialog:
        def __init__(self, _path, config, **_kwargs):
            identities.append(config.get("_active_device_fingerprint"))

        def show(self):
            pass

    for module in (launcher_monitor, cl):
        monkeypatch.setattr(module, "ControllerDialog", RecordingDialog)
        monkeypatch.setattr(module, "acquire_prompt_lock", lambda: 42)
    return identities


def monitor():
    launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
    launcher.context = FakeContext()
    launcher.watchers, launcher.global_key_watchers = {}, {}
    launcher.device_fingerprints, launcher.fingerprint_nodes = {}, {}
    launcher.recent_devices, launcher.open_apps = {}, monitor_support.open_apps()
    launcher.active_prompt, launcher.last_global_shortcut = None, 0.0
    launcher.watch_controller = lambda *_a, **_k: None
    launcher.watch_global_key = lambda *_a, **_k: None
    return launcher


def test_monitor_registra_com_a_identidade_ja_salva(pad, opened):
    properties, identity = pad
    launcher = monitor()
    launcher.register_gamepad(NODE, properties, initial=True)
    assert launcher.device_fingerprints == {NODE: identity}


def test_conectar_abre_com_a_mesma_identidade(pad, opened):
    properties, identity = pad
    launcher = monitor()
    launcher.register_gamepad(NODE, properties, initial=False)
    monitor_support.settle()
    assert opened == [identity]


def test_atalho_do_controle_abre_com_a_mesma_identidade(pad, opened):
    properties, identity = pad
    monitor().open_from_global_shortcut(NODE, properties, identity)
    assert opened == [identity]


def test_tecla_global_abre_com_a_mesma_identidade(pad, opened):
    _properties, identity = pad
    launcher = monitor()
    launcher.watchers = {NODE: None}
    launcher.open_from_global_key()
    assert opened == [identity]


def test_open_launcher_abre_com_a_mesma_identidade(pad, opened, monkeypatch):
    _properties, identity = pad
    monkeypatch.setattr(cl, "announce", lambda _fd: None)
    monkeypatch.setattr(cl, "GLib", SimpleNamespace(unix_signal_add=lambda *_a: 0, PRIORITY_DEFAULT=0))
    monkeypatch.setattr(cl, "Gtk", SimpleNamespace(main=lambda: None))
    assert cl.open_launcher_once(NODE) == 0
    assert opened == [identity]


def test_tecla_global_usa_as_propriedades_udev_do_teclado(monkeypatch):
    """`ID_INPUT_KEYBOARD` do udev vale para um teclado sem A, Z e Enter."""
    class Keypad(FakePad):
        def capabilities(self, **_kwargs):
            return {evdev.ecodes.EV_KEY: [evdev.ecodes.KEY_PRESENTATION]}

    monkeypatch.setattr(evdev, "InputDevice", Keypad)
    monkeypatch.setattr(pyudev, "Devices", SimpleNamespace(
        from_device_file=lambda _context, _node: SimpleNamespace(properties={"ID_INPUT_KEYBOARD": "1"})))
    launcher = monitor()
    launcher.register_global_key_device(NODE)
    assert list(launcher.global_key_watchers) == [NODE]


def test_configurador_ve_a_mesma_identidade(pad):
    _properties, expected = pad
    assert identity.fingerprint_for_path(NODE) == expected
    assert [(item["id"], item["name"], item["nodes"]) for item in identity.scan_connected_gamepads()] == [
        (expected, NAME, [NODE])]


def test_varredura_junta_os_nos_do_mesmo_controle(pad, monkeypatch):
    properties, expected = pad
    nodes = [SimpleNamespace(device_node=f"/dev/input/event{n}", properties=properties) for n in (7, 8)]
    monkeypatch.setattr(FakeContext, "list_devices", lambda _self, **_k: nodes, raising=False)
    (item,) = identity.scan_connected_gamepads()
    assert (item["id"], item["nodes"]) == (expected, ["/dev/input/event7", "/dev/input/event8"])


@pytest.mark.parametrize("codes, expected", [
    ([evdev.ecodes.BTN_SOUTH], True), ([evdev.ecodes.BTN_TRIGGER], True),
    ([evdev.ecodes.KEY_A, evdev.ecodes.BTN_LEFT], False), ([], False)])
def test_o_que_e_um_controle(codes, expected):
    assert identity.is_gamepad(SimpleNamespace(capabilities=lambda: {evdev.ecodes.EV_KEY: codes})) is expected


def test_dispositivo_que_some_durante_a_leitura_nao_e_controle():
    def gone():
        raise OSError("No such device")
    assert identity.is_gamepad(SimpleNamespace(capabilities=gone)) is False


def test_monitor_e_configurador_gravam_o_mesmo_detalhe_no_catalogo(pad, opened):
    """O configurador guardava `device:054c:...` e o monitor `054c:...`: um trocava o texto do outro."""
    properties, expected = pad
    monitor().register_gamepad(NODE, properties, initial=True)
    (item,) = identity.scan_connected_gamepads()
    assert item["detail"] == device_catalog.load_known_devices()[expected]["detail"]


def test_dois_nos_do_mesmo_controle_bluetooth_nao_abrem_duas_vezes(pad, opened):
    properties, _expected = pad
    launcher = monitor()
    launcher.offer("/dev/input/event7", properties)
    launcher.active_prompt = None
    launcher.offer("/dev/input/event8", properties)
    assert len(opened) == 1


@pytest.mark.parametrize("properties, uniq, expected", [
    ({"ID_BUS": "bluetooth", "ID_PATH": BT_ADAPTER_PATH}, "aa:bb:cc:dd:ee:01", "bluetooth:aa:bb:cc:dd:ee:01"),
    ({"ID_BUS": "bluetooth", "ID_PATH": BT_ADAPTER_PATH}, "aa:bb:cc:dd:ee:02", "bluetooth:aa:bb:cc:dd:ee:02"),
    ({"ID_BUS": "bluetooth", "ID_PATH": BT_ADAPTER_PATH}, "", f"path:{BT_ADAPTER_PATH}"),
    ({"ID_BUS": "usb", "ID_PATH": "pci-0000:00:14.0-usb-0:2:1.0"}, "aa:bb:cc:dd:ee:01",
     "path:pci-0000:00:14.0-usb-0:2:1.0"),
])
def test_bluetooth_pelo_endereco_do_controle(properties, uniq, expected):
    """Dois controles no mesmo adaptador Bluetooth são distintos; o `uniq` só vale no Bluetooth."""
    assert identity.controller_fingerprint(properties, NAME, NODE, uniq) == expected


@pytest.mark.parametrize("serial, port", [("a1b2c3d4e5f6", "1"), ("f6e5d4d4e5f6", "1"), ("a1b2c3d4e5f6", "3")])
def test_dongle_8bitdo_nao_depende_do_serial_nem_da_porta(serial, port):
    """Uso real (20/12): o dongle informou outro serial e passou pelas portas 1, 2 e 3."""
    properties = {"ID_BUS": "usb", "ID_VENDOR_ID": "2dc8", "ID_MODEL_ID": "3106", "ID_SERIAL_SHORT": serial,
                  "ID_PATH": f"pci-0000:00:14.0-usb-0:{port}:1.0"}
    assert identity.controller_fingerprint(properties, NAME, NODE) == f"device:2dc8:3106:{NAME}"
    assert identity.legacy_fingerprint(properties, NAME, NODE) == f"serial:{serial}"


def test_detalhe_do_bluetooth_e_o_endereco():
    assert device_catalog.fingerprint_detail("bluetooth:0a:1b:2c:3d:4e:5f") == "0a:1b:2c:3d:4e:5f"
