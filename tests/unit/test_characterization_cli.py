"""Contrato de linha de comando entre o monitor e o configurador (0.13.2).

O monitor abre o configurador (engrenagem e editor do aplicativo pelo Y) e o configurador abre o
Launcher ("Abrir Launcher"). Cada lado monta a linha de comando do outro; aqui as linhas montadas
de verdade pelos métodos são passadas ao `argparse` real do outro lado. Se um lado mudar um nome
de opção sem o outro, este teste falha. Os métodos rodam com um `self` mínimo e `Popen` falso:
nenhuma janela e nenhum processo real.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from system import instance  # noqa: E402
import config_main  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.launcher import app_editor as launcher_app_editor, window as launcher_window  # noqa: E402


class _Parsed(Exception):
    def __init__(self, namespace):
        super().__init__("parsed")
        self.namespace = namespace


def parse_with_main(module, argv: list[str], monkeypatch) -> argparse.Namespace:
    """Roda `module.main()` só até o `parse_args`, com `argv`, e devolve o resultado."""
    original = argparse.ArgumentParser.parse_args

    def parse_and_stop(self, args=None, namespace=None):
        raise _Parsed(original(self, args, namespace))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parse_and_stop)
    monkeypatch.setattr(sys, "argv", [argv[0], *argv[1:]])
    with pytest.raises(_Parsed) as caught:
        module.main()
    return caught.value.namespace


@pytest.fixture
def popen_calls(monkeypatch):
    calls: list[list[str]] = []

    def fake_popen(command, **_kwargs):
        calls.append(list(command))
        return SimpleNamespace(poll=lambda: None)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    fake_glib = SimpleNamespace(timeout_add=lambda *a, **k: 0)
    monkeypatch.setattr(launcher_app_editor, "GLib", fake_glib)
    monkeypatch.setattr(cg, "GLib", fake_glib)
    return calls


def launcher_self(device_path, mode="gamepad", closed=None):
    closed = [] if closed is None else closed
    fake = SimpleNamespace(
        device_path=device_path, app_editor_active=False, closed=False, mode="picker",
        apps=[{"name": "A", "command": "/bin/true"}, {"name": "B", "command": "/bin/true"}], selection=1,
        input_tracker=SimpleNamespace(mode=mode), close=lambda to="": closed.append(to), stop_app_editor=lambda: None,
        window=SimpleNamespace(set_keep_above=lambda _v: None), _release_keyboard=lambda: None,
        _poll_app_editor=lambda: False, cancel_app_request=lambda: None,
    )
    fake.open_over_launcher = lambda command: launcher_window.ControllerDialog.open_over_launcher(fake, command)
    return fake


@pytest.mark.parametrize("device", ["/dev/input/event24", None])
def test_engrenagem_do_launcher_abre_o_configurador_com_opcoes_que_ele_aceita(popen_calls, monkeypatch, device):
    closed = []
    launcher_window.ControllerDialog.open_settings(launcher_self(device, mode="keyboard", closed=closed))
    assert closed == ["settings"], "o Launcher fecha (e solta o controle) antes de o configurador abrir o seu leitor"
    [command] = popen_calls
    assert command[0] == "/usr/bin/fastpad-config"
    args = parse_with_main(config_main, command, monkeypatch)
    assert args.input_mode == "keyboard"
    assert args.device == device
    assert args.edit_app_index is None


@pytest.mark.parametrize("device", ["/dev/input/event24", None])
def test_editar_pelo_y_abre_o_editor_do_aplicativo_selecionado(popen_calls, monkeypatch, device):
    closed = []
    editing = launcher_self(device, closed=closed)
    launcher_window.ControllerDialog.edit_selected_app(editing)
    assert closed == [], "o editor do iniciador abre por cima do Launcher, sem fechá-lo"
    assert editing.app_editor_active is True
    [command] = popen_calls
    assert command[0] == "/usr/bin/fastpad-config"
    args = parse_with_main(config_main, command, monkeypatch)
    assert args.edit_app_index == 1
    assert args.device == device
    assert args.input_mode == "gamepad"


@pytest.mark.parametrize("device", ["/dev/input/event7", None])
def test_abrir_launcher_do_configurador_usa_opcoes_que_o_monitor_aceita(popen_calls, monkeypatch, device):
    monkeypatch.setattr(instance, "release_config_window_lock", lambda: None)
    editor = SimpleNamespace(persist_changes=lambda: True, input_tracker=SimpleNamespace(mode="gamepad"),
                             nav_path=device, _release_navigation_device=lambda: None,
                             _check_launcher_started=lambda *_a: False)
    cg.Editor.open_launcher(editor)
    [command] = popen_calls
    assert command[0] == "/usr/bin/fastpad-monitor"
    args = parse_with_main(cl, command, monkeypatch)
    assert args.open_launcher is True
    assert args.device == device
    assert args.input_mode == "gamepad"


def test_pontos_de_entrada_repassam_todos_os_argumentos():
    for wrapper, module in (("fastpad-config", "config_main.py"),
                            ("fastpad-monitor", "monitor_main.py")):
        text = (ROOT / "debian/usr/bin" / wrapper).read_text(encoding="utf-8")
        assert f'/usr/lib/fastpad/{module} "$@"' in text, wrapper


@pytest.mark.parametrize("device", ["/dev/input/event24", None])
def test_comando_bluetooth_direto_usa_opcoes_que_o_configurador_aceita(monkeypatch, device):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    command = instance.bluetooth_command("gamepad", device_path=device)
    assert command[0] == "/usr/bin/fastpad-config"
    args = parse_with_main(config_main, command, monkeypatch)
    assert args.bluetooth is True
    assert args.input_mode == "gamepad"
    assert args.device == device
    assert args.edit_app_index is None


def test_comando_de_preparar_o_sistema_usa_opcoes_que_o_configurador_aceita(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    args = parse_with_main(config_main, instance.setup_command("keyboard"), monkeypatch)
    assert args.system_setup is True and args.bluetooth is False
    assert args.input_mode == "keyboard" and args.device is None
