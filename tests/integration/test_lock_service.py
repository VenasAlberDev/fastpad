"""O serviço mantém a tela de bloqueio aberta conforme a opção, e a reabre se cair."""
import sys
import types

import pytest

from launcher import monitor
from system import lock_service, login_files
from system.lock_service import LockService


@pytest.fixture
def make():
    services = []

    def build(code):
        now = types.SimpleNamespace(value=1000.0)
        service = LockService([sys.executable, "-c", code], clock=lambda: now.value)
        service.now = now
        services.append(service)
        return service
    yield build
    for service in services:
        service.stop()


def test_abre_com_a_opcao_e_encerra_sem_ela(make):
    service = make("import time; time.sleep(60)")
    service.keep(False)
    assert service.process is None
    service.keep(True)
    process = service.process
    service.keep(True)
    assert service.process is process and process.poll() is None
    service.keep(False)
    assert process.poll() is not None and service.process is None


def test_reabre_na_hora_a_que_estava_firme_e_espera_cada_vez_mais_pela_que_cai_ao_abrir(make):
    service = make("raise SystemExit(1)")
    service.keep(True)
    service.process.wait(10)
    service.now.value += lock_service.STEADY_SECONDS
    first = service.process
    service.keep(True)
    assert service.process not in (None, first)
    waits = []
    for _ in range(9):
        service.process.wait(10)
        service.keep(True)
        assert service.process is None
        waits.append(service.wait)
        service.now.value += service.wait
        service.keep(True)
        assert service.process is not None
    assert waits == [2, 4, 8, 16, 32, 64, 128, 256, 300]


def test_programa_que_nao_abre_nao_derruba_o_servico():
    service = LockService(["/nao/existe"], clock=lambda: 0.0)
    service.keep(True)
    assert service.process is None and service.retry_at > 0


def test_o_servico_segue_a_opcao_e_publica_so_quando_muda(monkeypatch):
    config = {"lock_screen": True, "login_background": "/a.png", "sounds_enabled": True, "sounds_volume": 60}
    asked, published = [], []
    monkeypatch.setattr(monitor.STORE, "load", lambda: dict(config))
    monkeypatch.setattr(login_files, "signature", lambda *wanted: wanted)
    monkeypatch.setattr(login_files, "publish", lambda *wanted: published.append(wanted))
    launcher = monitor.ControllerLauncher.__new__(monitor.ControllerLauncher)
    launcher.lock_service = types.SimpleNamespace(keep=asked.append)
    launcher.check_screens()
    launcher.check_screens()
    config.update(lock_screen=False, login_background="", sounds_enabled=False)
    assert launcher.check_screens()
    assert asked == [True, True, False] and published == [("/a.png", 60), ("", 0)]
