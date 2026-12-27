"""Iniciar, trazer para a frente e fechar um aplicativo, sem GTK; e o processo irmão."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from launcher import app_actions  # noqa: E402
from system import instance, processes, x11_windows  # noqa: E402

APP = {"name": "Jogo", "command": "jogo --tela cheia", "arguments": "'arquivo 1'"}


@pytest.fixture
def started(monkeypatch):
    calls = []
    for name in ("_launched_at", "_launched"):      # o que um teste abriu não é "ainda abrindo" no seguinte
        monkeypatch.setattr(app_actions, name, {})

    class Child:
        pid = 4242

    monkeypatch.setattr(app_actions.subprocess, "Popen", lambda argv, **kw: calls.append((argv, kw)) or Child())
    return calls


@pytest.fixture
def no_window(monkeypatch):
    monkeypatch.setattr(app_actions, "_launched_at", {})
    monkeypatch.setattr(processes, "application_process_pids", lambda app: [1])
    monkeypatch.setattr(x11_windows, "find_app_window_ids", lambda *a, **k: [])
    monkeypatch.setattr(x11_windows, "activate_window_by_title", lambda title: False)


def test_launch_starts_the_command_in_its_own_session(started):
    app_actions.launch(APP)
    (argv, options), = started
    assert argv == ["jogo", "--tela", "cheia", "arquivo 1"]
    assert options["start_new_session"] is True


def test_launch_without_command_tells_the_caller(started):
    with pytest.raises(ValueError):
        app_actions.launch({"name": "Vazio", "command": " "})
    assert started == []


def test_bring_to_front_falls_back_to_the_title(started, no_window, monkeypatch):
    titles = []
    monkeypatch.setattr(x11_windows, "activate_window_by_title", lambda title: titles.append(title) or True)
    assert app_actions.bring_to_front(APP) is True
    assert titles == ["Jogo"] and started == []


def test_bring_to_front_without_window_runs_the_command_again(started, no_window):
    assert app_actions.bring_to_front(APP) is True
    assert started[0][0][0] == "jogo"


def test_ainda_abrindo_sem_janela_nao_inicia_outra_copia(started, no_window):
    """Iniciado por aqui e escolhido de novo no Launcher antes de a janela aparecer."""
    app_actions.launch(APP)
    assert app_actions.bring_to_front(APP) is None
    assert len(started) == 1


def test_bring_to_front_stops_when_no_longer_wanted(started, no_window, monkeypatch):
    titles = []
    monkeypatch.setattr(x11_windows, "activate_window_by_title", lambda name: titles.append(name))
    assert app_actions.bring_to_front(APP, wanted=lambda: False) is False
    assert (titles, started) == ([], [])


def test_bring_to_front_reports_failure(no_window, monkeypatch):
    def fail(*_args, **_kwargs):
        raise OSError("não existe")

    monkeypatch.setattr(app_actions.subprocess, "Popen", fail)
    assert app_actions.bring_to_front(APP) is False


def test_title_activation_tries_wmctrl_then_xdotool(monkeypatch):
    tried = []
    monkeypatch.setattr(x11_windows, "_tool_output",
                        lambda args, timeout=0: tried.append(args) or ("" if args[0] == "xdotool" else None))
    assert x11_windows.activate_window_by_title("Jogo") is True
    assert tried == [["wmctrl", "-a", "Jogo"], ["xdotool", "search", "--name", "Jogo", "windowactivate"]]


def test_running_indices_survive_a_failing_app(monkeypatch):
    def running(app):
        if app["name"] == "ruim":
            raise OSError
        return app["name"] == "sim"

    monkeypatch.setattr(processes, "is_application_running", running)
    assert app_actions.running_indices([{"name": "sim"}, {"name": "ruim"}, {"name": "não"}, {"name": "sim"}]) == {0, 3}


def test_close_waits_until_the_app_leaves(monkeypatch):
    answers = [True, True, False]
    monkeypatch.setattr(processes, "close_application_processes", lambda app, kill_children=True: kill_children)
    monkeypatch.setattr(processes, "is_application_running", lambda app: answers.pop(0))
    assert app_actions.close(APP, kill_children=True) == (True, False)
    assert answers == []


def test_close_gives_up_after_the_timeout(monkeypatch):
    monkeypatch.setattr(app_actions, "CLOSE_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(processes, "close_application_processes", lambda app, kill_children=True: False)
    monkeypatch.setattr(processes, "is_application_running", lambda app: True)
    assert app_actions.close(APP) == (False, True)


def test_stop_kills_a_sibling_that_ignores_the_request():
    script = "import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);print('ok',flush=True);time.sleep(60)"
    process = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE)
    try:
        process.stdout.readline()
        began = time.monotonic()
        assert instance.stop(process) is True
        assert process.returncode == -9
        assert time.monotonic() - began >= 1.9
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.kill()


def test_config_window_lock_cycle(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    descriptor = instance.acquire_config_window_lock()
    assert instance.config_window_is_open()
    assert instance.acquire_prompt_lock() is None
    instance.release_config_window_lock()
    assert not instance.config_window_is_open()
    instance.reacquire_config_window_lock()
    assert instance.config_window_is_open()
    instance.close_config_window_lock()
    assert not instance.config_window_is_open()
    with pytest.raises(OSError):
        os.fstat(descriptor)
    instance.release_config_window_lock()      # sem lock: não faz nada
    instance.reacquire_config_window_lock()
    assert not instance.config_window_is_open()
