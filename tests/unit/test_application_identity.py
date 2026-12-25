"""Reconhecer os processos de um aplicativo pelo comando, inclusive o que vem do menu do sistema."""
from types import SimpleNamespace

import pytest

from launcher import process_identity
from launcher.process_identity import application_identity
from system import processes, x11_windows

MENU_FLATPAK = ("/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=heroic --file-forwarding "
                "com.heroicgameslauncher.hgl")


@pytest.mark.parametrize("command", [MENU_FLATPAK, "flatpak run com.heroicgameslauncher.hgl"])
def test_flatpak_is_found_with_or_without_options_before_the_id(monkeypatch, command):
    listing = "com.outro.App\t10\ncom.heroicgameslauncher.hgl\t42\n"
    monkeypatch.setattr(processes.subprocess, "run", lambda *_a, **_k: SimpleNamespace(stdout=listing))
    assert processes.application_process_pids({"command": command}) == [42]


def test_flatpak_without_an_id_matches_nothing(monkeypatch):
    monkeypatch.setattr(processes.subprocess, "run", lambda *_a, **_k: SimpleNamespace(stdout="com.outro.App\t10\n"))
    assert processes.application_process_pids({"command": "flatpak run --branch=stable"}) == []


def test_identity_tells_apart_what_the_processes_tell_apart():
    identity = application_identity
    assert identity({"command": MENU_FLATPAK}) == identity({"command": "flatpak run com.heroicgameslauncher.hgl"})
    assert identity({"command": "libreoffice --writer"}) == identity({"command": "libreoffice --calc"})
    assert identity({"command": "/usr/bin/firefox"}) == identity({"command": "firefox"})
    assert identity({"command": "firefox"}) != identity({"command": "steam"})
    assert identity({"command": "env --chdir=/tmp A=1 firefox"}) == identity({"command": "firefox"})
    assert identity({"command": ""}) is None
    assert identity({"command": '"sem fim'}) is None


def test_menu_flatpak_is_closed_and_its_window_found_by_the_id(monkeypatch):
    calls = []
    monkeypatch.setattr(processes.subprocess, "run",
                        lambda argv, **_k: calls.append(argv) or SimpleNamespace(returncode=0))
    assert processes.close_application_processes({"command": MENU_FLATPAK})
    assert calls == [["flatpak", "kill", "com.heroicgameslauncher.hgl"]]
    assert x11_windows.app_window_class_hints({"command": MENU_FLATPAK}) == ["hgl"]


def test_identity_is_worked_out_once_per_command(monkeypatch):
    """Andar em "Todos os aplicativos" relia o comando de todo o menu rápido, para cada linha, a cada passo."""
    split, read = process_identity.shlex.split, []
    monkeypatch.setattr(process_identity.shlex, "split", lambda text: read.append(text) or split(text))
    app = {"command": "/opt/so-deste-teste --a", "arguments": "--b"}
    first = application_identity(app)
    count = len(read)
    assert count and application_identity(dict(app)) == first and len(read) == count
    assert application_identity({"command": "python3", "arguments": "a.py"}) != application_identity(
        {"command": "python3", "arguments": "b.py"}), "os argumentos também contam"
