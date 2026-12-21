"""O Remapear e o monitor usam a mesma regra para dizer quais dispositivos servem para o atalho global."""
import sys
from pathlib import Path
from types import SimpleNamespace

import evdev
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import monitor_main as cl  # noqa: E402
import pyudev  # noqa: E402
from devices import key_reader  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402

cl.initialize_runtime_dependencies()
NODE = "/dev/input/event-falso"
ONLY_KEYS = {"ID_INPUT": "1", "ID_INPUT_KEY": "1"}
KEYBOARD = {**ONLY_KEYS, "ID_INPUT_KEYBOARD": "1"}
A, Z, ENTER, NITRO = 30, 44, 28, 425
LEFT_CLICK, SOUTH, TOUCH = 0x110, 0x130, 0x14A

DEVICES = {
    "teclado": (KEYBOARD, [A, Z, ENTER], True),
    "botoes-do-notebook": (ONLY_KEYS, [148, NITRO], True),
    "teclado-numerico": (KEYBOARD, [79, 80, 81], True),
    "teclado-com-mouse": ({**KEYBOARD, "ID_INPUT_MOUSE": "1"}, [A, Z, ENTER, LEFT_CLICK], True),
    "teclado-com-mouse-sem-udev": ({}, [A, Z, ENTER, LEFT_CLICK], True),
    "mouse-com-teclas": ({**ONLY_KEYS, "ID_INPUT_MOUSE": "1"}, [LEFT_CLICK, 158], False),
    "controle": ({**ONLY_KEYS, "ID_INPUT_JOYSTICK": "1"}, [SOUTH, 172], False),
    "touchpad": ({}, [TOUCH], False),
    "sem-teclas": ({}, [], False),
}


@pytest.fixture(params=DEVICES.values(), ids=DEVICES)
def device(request, monkeypatch):
    properties, keys, expected = request.param
    fake = SimpleNamespace(name="falso", close=lambda: None, capabilities=lambda **_k: {evdev.ecodes.EV_KEY: keys})
    monkeypatch.setattr(evdev, "InputDevice", lambda _node: fake)
    monkeypatch.setattr(evdev, "list_devices", lambda: [NODE])
    monkeypatch.setattr(pyudev, "Context", lambda: None)
    monkeypatch.setattr(pyudev, "Devices", SimpleNamespace(
        from_device_file=lambda _context, _node: SimpleNamespace(properties=properties)))
    monkeypatch.setattr(key_reader, "read_keys", lambda *_a, **_k: None)
    monkeypatch.delenv("FASTPAD_NO_EVDEV_CAPTURE", raising=False)
    return expected


def test_monitor_escuta(device):
    launcher = object.__new__(launcher_monitor.ControllerLauncher)
    launcher.context, launcher.global_key_watchers = None, {}
    launcher.watch_global_key = lambda *_a: None
    launcher.register_global_key_device(NODE)
    assert (NODE in launcher.global_key_watchers) is device


def test_remapear_captura(device):
    capture = key_reader.KeyCapture(lambda *_a: None)
    started = capture.start()
    capture.stop()
    assert bool(started) is device
