"""O início automático do app só acontece quando o controle CONECTA.

Code review da 1.0.0-beta.1: `ControllerDialog.show()` sempre agendava
`autostart_app_for_connected_device` quando havia controle. Abrir o Launcher pelo atalho global
(HOME+SELECT+START) com um controle que tem app de início automático iniciava/ativava o app e fechava o
seletor 180 ms depois: o usuário nunca chegava ao seletor com aquele controle.
Sem janelas: dublês para GTK, evdev e o trava do Launcher.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config.store import STORE  # noqa: E402
import monitor_support  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()


class FakeInputDevice:
    name = "Pad falso"

    def __init__(self, path):
        self.path = path

    def absinfo(self, _code):
        raise OSError("sem eixo")

    def capabilities(self, **_kwargs):
        return {}

    def close(self):
        pass


@pytest.fixture
def timers(monkeypatch):
    scheduled = []
    fake_glib = SimpleNamespace(timeout_add=lambda ms, fn, *a: scheduled.append(fn) or 1,
                                idle_add=lambda fn, *a: 1,
                                SOURCE_REMOVE=False, SOURCE_CONTINUE=True)
    monkeypatch.setattr(launcher_window, "GLib", fake_glib)
    monkeypatch.setattr(cl.evdev, "InputDevice", FakeInputDevice)
    return scheduled


def dialog_self(autostart):
    fake = SimpleNamespace(
        device_path="/dev/input/event7", autostart=autostart, process_event=None, config={}, from_settings=False,
        window=SimpleNamespace(show_all=lambda: None, set_keep_above=lambda _v: None, is_active=lambda: False),
        revealer=SimpleNamespace(set_reveal_child=lambda _v: None),
        start_focus_acquisition=lambda: None,
        start_gamepads=lambda: None, start_bluetooth_watch=lambda: None, start_level_watch=lambda: None,
        reader=SimpleNamespace(active="/dev/input/event7"),
        _release_keep_above_if_unfocused=lambda: False,
        prompt_lock_fd=None, offer_system_setup=lambda: False,
    )
    fake.autostart_app_for_connected_device = lambda: False
    return fake


@pytest.mark.parametrize("autostart", [True, False])
def test_show_so_agenda_o_inicio_automatico_quando_pedido(timers, autostart):
    fake = dialog_self(autostart)
    launcher_window.ControllerDialog.show(fake)
    assert (fake.autostart_app_for_connected_device in timers) is autostart


def launcher_for_offer(monkeypatch):
    created = []

    class RecordingDialog:
        def __init__(self, device_path, config, **kwargs):
            created.append(kwargs)

        def show(self):
            pass

    monkeypatch.setattr(launcher_monitor, "ControllerDialog", RecordingDialog)
    monkeypatch.setattr(cl.evdev, "InputDevice", FakeInputDevice)
    monkeypatch.setattr(launcher_monitor, "is_gamepad", lambda _dev: True)
    monkeypatch.setattr(launcher_monitor, "acquire_prompt_lock", lambda: 42)
    monkeypatch.setattr(STORE, "load", lambda: {**sample_config(), "any_controller": True})
    launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
    launcher.active_prompt = None
    launcher.recent_devices = {}
    launcher.prompt_closed = lambda *_a: None
    launcher.last_global_shortcut = 0.0
    return launcher, created


def test_offer_repassa_o_pedido_de_inicio_automatico(monkeypatch):
    launcher, created = launcher_for_offer(monkeypatch)
    launcher.offer("/dev/input/event7", {"ID_SERIAL_SHORT": "A"}, autostart=True)
    launcher.active_prompt = None
    launcher.offer("/dev/input/event8", {"ID_SERIAL_SHORT": "B"}, force=True)
    assert [kwargs.get("autostart", False) for kwargs in created] == [True, False]


def test_atalho_global_abre_o_seletor_sem_inicio_automatico(monkeypatch):
    launcher, created = launcher_for_offer(monkeypatch)
    launcher.open_from_global_shortcut("/dev/input/event7", {"ID_SERIAL_SHORT": "A"}, "serial:A")
    assert [kwargs.get("autostart", False) for kwargs in created] == [False]


def test_conexao_do_controle_pede_inicio_automatico(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cl.evdev, "InputDevice", FakeInputDevice)
    monkeypatch.setattr(launcher_monitor, "is_gamepad", lambda _dev: True)
    launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
    launcher.watchers, launcher.device_fingerprints, launcher.fingerprint_nodes = {}, {}, {}
    launcher.recent_devices, launcher.open_apps = {}, monitor_support.open_apps()
    launcher.active_prompt = None
    launcher.watch_controller = lambda *a, **k: None
    offered = []
    launcher.offer = lambda *a, **k: offered.append(k)
    for any_controller, devices in ((True, []), (False, [{"id": "serial:A", "name": "A"}])):
        write_config({**sample_config(), "any_controller": any_controller, "autolaunch_devices": devices})
        launcher.device_fingerprints, launcher.fingerprint_nodes = {}, {}
        offered.clear()
        launcher.register_gamepad("/dev/input/event7", {"ID_SERIAL_SHORT": "A"}, initial=False)
        monitor_support.settle()
        assert offered and all(kwargs.get("autostart") is True for kwargs in offered), (any_controller, offered)
