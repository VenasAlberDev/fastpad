"""Aplicativo do Launcher, ou programa iniciado por ele, em execução — com processos de verdade."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from system import processes  # noqa: E402
from system.open_apps import OpenAppsTracker  # noqa: E402

REAL = os.path.realpath(sys.executable)
SLEEP = "import time; time.sleep(60)"
# O "Heroic" abre um lançador, que abre o "jogo" em outra sessão e escreve o PID dele.
APP = f"""
import subprocess, sys, time
helper = '''
import subprocess, sys, time
game = subprocess.Popen([{REAL!r}, "-c", {SLEEP!r}], start_new_session=True)
open(sys.argv[1], "w").write(str(game.pid) + "\\\\n")
time.sleep(60)
'''
subprocess.Popen([{REAL!r}, "-c", helper, sys.argv[1]])
time.sleep(60)
"""


def wait_for(condition, message, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError(message)


class App:
    def __init__(self, tmp_path):
        self.link = tmp_path / f"fkheroic{os.getpid()}"
        self.link.symlink_to(sys.executable)
        self.out = tmp_path / "game.pid"
        self.config = {"name": "Heroic", "command": str(self.link), "arguments": ""}
        self.process, self.game = None, None

    def start(self):
        self.process = subprocess.Popen([str(self.link), "-c", APP, str(self.out)], start_new_session=True)
        wait_for(lambda: self.out.exists() and self.out.read_text().endswith("\n"), "o jogo não abriu")
        self.game = int(self.out.read_text())

    def close_app(self):
        """Fecha o Heroic e o lançador; só o jogo fica, sem pai e em outra sessão."""
        family = processes.application_family([self.process.pid])
        for pid in [self.process.pid, *family]:
            if pid != self.game:
                os.kill(pid, signal.SIGKILL)
        self.process.wait()
        wait_for(lambda: not processes.is_application_running(self.config), "o app não fechou")

    def close_game(self):
        os.kill(self.game, signal.SIGKILL)
        wait_for(lambda: self.game not in processes.process_table(), "o jogo não fechou")


@pytest.fixture
def app(tmp_path):
    value = App(tmp_path)
    yield value
    if value.process is not None:
        pids = [value.process.pid, *processes.application_family([value.process.pid])]
        for pid in {*pids, value.game} - {None}:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        value.process.wait()


def tracker():
    return OpenAppsTracker(processes.application_process_pids, processes.application_family, processes.process_table)


def test_aplicativo_aberto_fora_do_launcher_conta(app):
    apps, value = [app.config], tracker()
    assert value.running(apps) == ""
    app.start()
    assert value.running(apps) == "Heroic"


def test_jogo_continua_contando_depois_que_o_aplicativo_fecha(app):
    apps, value = [app.config], tracker()
    app.start()
    value.sample(apps)
    app.close_app()
    value.sample(apps)
    assert value.running(apps) == "Heroic"
    app.close_game()
    assert value.running(apps) == ""


def test_a_thread_do_monitor_fotografa_sozinha(app):
    apps, value, stop = [app.config], tracker(), threading.Event()
    thread = threading.Thread(target=value.watch, args=(lambda: apps, stop, 0.05))
    app.start()
    thread.start()
    try:
        wait_for(lambda: app.game in value._members.get((app.config["command"], ""), {}), "o jogo não foi visto")
    finally:
        stop.set()
        thread.join(10)
    assert not thread.is_alive()
    app.close_app()
    assert value.running(apps) == "Heroic"


class FakeProcesses:
    """Tabela de processos controlada: {pid: (ppid, sid, início)}."""

    def __init__(self):
        self.table, self.named, self.searches = {1: (0, 1, 0)}, [], 0

    def tracker(self):
        return OpenAppsTracker(self.find, processes.application_family, lambda: dict(self.table))

    def find(self, _app):
        self.searches += 1
        return [pid for pid in self.named if pid in self.table]


APPS = [{"name": "Heroic", "command": "heroic", "arguments": ""}]


def test_pid_reaproveitado_nao_vale_como_o_antigo():
    fake = FakeProcesses()
    fake.table[900001] = (1, 900001, 50)
    fake.named = [900001]
    value = fake.tracker()
    assert value.running(APPS) == "Heroic"
    fake.named = []
    assert value.running(APPS) == "Heroic"
    fake.table[900001] = (1, 900001, 99)
    assert value.running(APPS) == ""


def test_filho_do_jogo_que_ficou_sozinho_tambem_conta():
    fake = FakeProcesses()
    fake.table.update({900001: (1, 900001, 50), 900002: (900001, 900002, 51)})
    fake.named = [900001]
    value = fake.tracker()
    value.sample(APPS)
    del fake.table[900001]
    fake.table[900002] = (1, 900002, 51)
    fake.table[900003] = (900002, 900003, 52)          # o lançador do jogo abre o jogo
    value.sample(APPS)
    del fake.table[900002]
    fake.table[900003] = (1, 900003, 52)
    assert value.running(APPS) == "Heroic"


def test_aplicativo_removido_da_configuracao_deixa_de_contar():
    fake = FakeProcesses()
    fake.table[900001] = (1, 900001, 50)
    fake.named = [900001]
    value = fake.tracker()
    value.sample(APPS)
    fake.named = []
    assert value.running([]) == ""
    assert value.running(APPS) == ""


def test_sem_processo_novo_a_fotografia_nao_procura_os_aplicativos():
    """O monitor fica ligado o dia todo: parado, só lê a tabela. Uma mudança vale duas buscas (fork e exec)."""
    fake = FakeProcesses()
    value = fake.tracker()
    counts = []
    for step in range(8):
        if step == 4:
            fake.table[900005] = (1, 900005, 60)
        value.sample(APPS)
        counts.append(fake.searches)
    assert counts == [1, 2, 2, 2, 3, 4, 4, 4]


def test_falha_numa_fotografia_nao_encerra_a_observacao():
    fake, stop, calls = FakeProcesses(), threading.Event(), []

    def load():
        calls.append(1)
        if len(calls) == 1:
            raise OSError("configuração ilegível")
        stop.set()
        return APPS

    fake.tracker().watch(load, stop, 0.01)
    assert len(calls) == 2 and fake.searches == 1


def test_program_opened_from_all_applications_counts_until_it_exits(monkeypatch):
    from launcher import app_actions
    table = {50: (1, 50, 1)}
    tracker = OpenAppsTracker(lambda app: [50] if app["command"] == "vlc" and 50 in table else [],
                              lambda _pids, _table: {}, lambda: dict(table))
    now = [100.0]
    monkeypatch.setattr(app_actions, "_launched", {})
    monkeypatch.setattr(app_actions, "_launched_at", {})
    monkeypatch.setattr(app_actions, "_popen", lambda _argv: SimpleNamespace(pid=50))
    monkeypatch.setattr(app_actions.time, "monotonic", lambda: now[0])
    app_actions.launch({"name": "VLC", "command": "vlc", "arguments": ""})
    watched = lambda: app_actions.with_launched([], tracker.is_open)  # noqa: E731
    assert tracker.running(watched()) == "VLC"
    now[0] += 3600
    assert tracker.running(watched()) == "VLC"
    table.clear()
    assert tracker.running(watched()) == ""
    assert watched() == []          # esquecido: aberto depois por fora, não conta mais
