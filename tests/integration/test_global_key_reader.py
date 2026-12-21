"""Leitor de teclas único (`devices/key_reader.py`) para o remapeador e o atalho global do teclado."""
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import evdev
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from config.store import STORE  # noqa: E402
import pyudev  # noqa: E402
from devices import key_reader  # noqa: E402

cl.initialize_runtime_dependencies()
NODE = "/dev/input/event-falso"
KEYBOARD = {"ID_INPUT": "1", "ID_INPUT_KEY": "1", "ID_INPUT_KEYBOARD": "1"}
F5 = 63


class Keyboard:
    name = "teclado"
    opened = []

    def __init__(self, node=NODE):
        self.opened.append(node)
        self.queue = []
        self.fd, self._w = os.pipe()

    def capabilities(self, **_kwargs):
        return {evdev.ecodes.EV_KEY: [30, 44, 28, F5]}

    def push(self, code, value):
        self.queue.append(SimpleNamespace(type=evdev.ecodes.EV_KEY, code=code, value=value))
        os.write(self._w, b"x")

    def read(self):
        os.read(self.fd, 4096)
        events, self.queue[:] = list(self.queue), []
        return events

    def close(self):
        pass


@pytest.fixture
def nodes(monkeypatch):
    """Propriedades udev por nó e os nós que foram abertos."""
    properties = {}
    Keyboard.opened = []

    def from_device_file(_context, node):
        if properties[node] is None:
            raise OSError("udev indisponível")
        return SimpleNamespace(properties=properties[node])

    monkeypatch.setattr(evdev, "InputDevice", Keyboard)
    monkeypatch.setattr(evdev, "list_devices", lambda: list(properties))
    monkeypatch.setattr(pyudev, "Context", lambda: None)
    monkeypatch.setattr(pyudev, "Devices", SimpleNamespace(from_device_file=from_device_file))
    return properties


def monitor():
    launcher = object.__new__(launcher_monitor.ControllerLauncher)
    launcher.context, launcher.global_key_watchers = None, {}
    launcher.watch_global_key = lambda *_a: None
    return launcher


@pytest.mark.parametrize("properties", [
    {"ID_INPUT": "1", "ID_INPUT_SWITCH": "1"},
    {"ID_INPUT": "1", "ID_INPUT_MOUSE": "1"},
    {"ID_INPUT": "1", "ID_INPUT_TOUCHPAD": "1"},
], ids=["tampa", "mouse", "touchpad"])
def test_no_sem_teclas_nao_e_aberto(nodes, properties):
    nodes[NODE] = properties
    launcher = monitor()
    launcher.register_global_key_device(NODE)
    assert (Keyboard.opened, launcher.global_key_watchers) == ([], {})


@pytest.mark.parametrize("properties", [KEYBOARD, {"ID_INPUT": "1", "ID_INPUT_KEY": "1"}, {}, None],
                         ids=["teclado", "so-teclas", "sem-propriedades", "udev-indisponivel"])
def test_na_duvida_o_teclado_continua_sendo_lido(nodes, properties):
    nodes[NODE] = properties
    launcher = monitor()
    launcher.register_global_key_device(NODE)
    assert list(launcher.global_key_watchers) == [NODE]


def test_remapeador_tambem_so_abre_nos_com_teclas(nodes, monkeypatch):
    monkeypatch.delenv("FASTPAD_NO_EVDEV_CAPTURE", raising=False)
    nodes.update({"/dev/a": KEYBOARD, "/dev/b": {"ID_INPUT": "1", "ID_INPUT_SWITCH": "1"}, "/dev/c": None})
    capture = key_reader.KeyCapture(lambda *_a: None)
    assert capture.start() == 2
    capture.stop()
    assert Keyboard.opened == ["/dev/a", "/dev/c"]


def test_soltar_e_repetir_nao_consultam_a_configuracao():
    device, stop, opened = Keyboard(), threading.Event(), []
    config = mock.Mock(return_value={"launcher_hotkey_code": F5, "launcher_hotkey_combo": []})
    launcher = object.__new__(launcher_monitor.ControllerLauncher)
    with mock.patch.object(STORE, "load", config), \
            mock.patch.object(cl.evdev, "InputDevice", lambda _node: device), \
            mock.patch.object(cl.GLib, "idle_add", lambda _func, *args: opened.append(args)):
        thread = threading.Thread(target=launcher.watch_global_key, args=(NODE, stop), daemon=True)
        thread.start()
        for value in (1, 2, 2, 2, 0):
            device.push(F5, value)
        limit = time.monotonic() + 2
        while (not opened or device.queue) and time.monotonic() < limit:
            time.sleep(0.01)
        time.sleep(0.05)
        stop.set()
        thread.join(2)
    assert opened == [(NODE, F5)]
    assert config.call_count == 1


def test_teclas_digitadas_nao_vao_para_o_log(caplog):
    """Privacidade (0.10.13): com o log em DEBUG, o leitor do atalho global não registra o que se digita; só o
    disparo do atalho. Substitui (beta.13) a busca de "raw KEY" e de `code, value` no código-fonte."""
    device, stop, opened = Keyboard(), threading.Event(), []
    typed = [30, 31, 32, 57, 18]       # A S D espaço E
    config = mock.Mock(return_value={"launcher_hotkey_code": F5, "launcher_hotkey_combo": [], "applications": []})
    launcher = object.__new__(launcher_monitor.ControllerLauncher)
    caplog.set_level("DEBUG")
    with mock.patch.object(STORE, "load", config), \
            mock.patch.object(cl.evdev, "InputDevice", lambda _node: device), \
            mock.patch.object(cl.GLib, "idle_add", lambda _func, *args: opened.append(args)):
        thread = threading.Thread(target=launcher.watch_global_key, args=(NODE, stop), daemon=True)
        thread.start()
        for code in typed:
            for value in (1, 2, 0):
                device.push(code, value)
        device.push(F5, 1)
        device.push(F5, 0)
        limit = time.monotonic() + 2
        while (not opened or device.queue) and time.monotonic() < limit:
            time.sleep(0.01)
        stop.set()
        thread.join(2)
    assert opened == [(NODE, F5)]
    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "HOTKEY trigger" in text
    for code in typed:
        name = evdev.ecodes.KEY[code]
        assert not any(f"code={code}" in r.getMessage() or name in r.getMessage() or f" {code}," in r.getMessage()
                       or f"[{code}" in r.getMessage() for r in caplog.records), f"tecla {name} no log:\n{text}"


def test_captura_do_remapeador_nao_registra_as_teclas(nodes, caplog):
    nodes[NODE] = KEYBOARD
    caplog.set_level("DEBUG")
    keyboard, got = Keyboard(), []
    capture = key_reader.KeyCapture(lambda code, _held: got.append(code), list_devices=lambda: [NODE],
                                    open_device=lambda _path: keyboard)
    assert capture.start() == 1
    for code in (30, 31, 32):
        keyboard.push(code, 1)
        keyboard.push(code, 0)
    limit = time.monotonic() + 2
    while len(got) < 3 and time.monotonic() < limit:
        time.sleep(0.01)
    capture.stop()
    assert got == [30, 31, 32]
    for code in (30, 31, 32):
        assert not any(evdev.ecodes.KEY[code] in r.getMessage() or f"={code}" in r.getMessage()
                       for r in caplog.records)
