"""O monitor só manda o sinal para quem tem a tela aberta E trata o sinal (senão encerraria o processo)."""
import fcntl
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

SRC = str(Path(__file__).resolve().parents[2] / "src")
sys.path.insert(0, SRC)

from system import open_screen  # noqa: E402

OWNER = """
import fcntl, os, signal, sys
sys.path.insert(0, sys.argv[2])
from system import open_screen
if sys.argv[3] == "trata":
    signal.signal(open_screen.TOGGLE_SIGNAL, lambda *_: os.write(1, b"sinal\\n"))
if sys.argv[3] == "volta":
    signal.signal(open_screen.RAISE_SIGNAL, lambda *_: os.write(1, b"volta\\n"))
descriptor = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR, 0o600)
fcntl.flock(descriptor, fcntl.LOCK_EX)
open_screen.announce(descriptor)
os.write(1, b"pronto\\n")
sys.stdin.read()
"""


@pytest.fixture
def owner(tmp_path):
    started = []

    def start(handling):
        process = subprocess.Popen([sys.executable, "-c", OWNER, str(tmp_path / "lock"), SRC, handling],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        started.append(process)
        assert process.stdout.readline() == "pronto\n"
        return process

    yield start
    for process in started:
        process.kill()
        process.communicate()


def test_quem_tem_a_tela_aberta_recebe_o_pedido(owner, tmp_path):
    process = owner("trata")
    assert open_screen.request_toggle(tmp_path / "lock") is True
    assert process.stdout.readline() == "sinal\n"
    assert process.poll() is None


def test_pedido_de_voltar_ao_foco_nao_se_confunde_com_o_de_fechar(owner, tmp_path):
    process = owner("volta")
    assert open_screen.request_toggle(tmp_path / "lock") is False
    assert open_screen.request_raise(tmp_path / "lock") is True
    assert process.stdout.readline() == "volta\n"
    assert process.poll() is None


def test_processo_que_nao_trata_o_sinal_nao_e_encerrado(owner, tmp_path):
    process = owner("ignora")
    assert open_screen.request_toggle(tmp_path / "lock") is False
    assert open_screen.request_raise(tmp_path / "lock") is False
    assert process.poll() is None


def test_lock_livre_nao_sinaliza_o_pid_que_ficou_no_arquivo(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "kill", lambda *_a: pytest.fail("sinal enviado"))
    (tmp_path / "lock").write_text(str(os.getpid()))
    assert open_screen.request_toggle(tmp_path / "lock") is False
    assert open_screen.request_toggle(tmp_path / "inexistente") is False


@pytest.mark.parametrize("content", ["", "texto", "0", "1", "-5"])
def test_conteudo_invalido_e_ignorado(tmp_path, monkeypatch, content):
    monkeypatch.setattr(os, "kill", lambda *_a: pytest.fail("sinal enviado"))
    (tmp_path / "lock").write_text(content)
    with open(tmp_path / "lock", "r+") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert open_screen.request_toggle(tmp_path / "lock") is False


def test_sinal_e_sigusr1():
    assert open_screen.TOGGLE_SIGNAL == signal.SIGUSR1


def refused_while_probing(path, probe, seconds=1.0):
    """Quantas vezes outro "processo" deixou de pegar a trava LIVRE enquanto `probe` a conferia sem parar."""
    import threading
    import time
    stop, refused = threading.Event(), [0]

    def keep_probing():
        while not stop.is_set():
            probe()
    thread = threading.Thread(target=keep_probing)
    thread.start()
    try:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            descriptor = os.open(path, os.O_RDWR)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            except BlockingIOError:
                refused[0] += 1
            finally:
                os.close(descriptor)
    finally:
        stop.set()
        thread.join()
    return refused[0]


def test_conferir_quem_tem_a_tela_nao_toma_a_trava(tmp_path):
    """Beta.13 (possível defeito 2 do plano, confirmado): `_owner` tomava a trava por um instante para ver se
    estava livre; quem tentasse abrir a tela nesse instante concluía que ela já estava aberta (42% das tentativas,
    com a conferência em laço)."""
    lock = tmp_path / "lock"
    lock.write_text("")
    assert refused_while_probing(lock, lambda: open_screen._owner(lock)) == 0


def test_conferir_se_as_configuracoes_estao_abertas_nao_toma_a_trava(tmp_path, monkeypatch):
    """O mesmo em `instance.config_window_is_open`, que o monitor chama a cada atalho: com a trava tomada por um
    instante, o configurador que a retoma (`reacquire_config_window_lock`) ficava sem ela."""
    from system import instance
    lock = tmp_path / "config.lock"
    lock.write_text("")
    monkeypatch.setattr(instance, "config_window_lock_path", lambda: lock)
    assert refused_while_probing(lock, instance.config_window_is_open) == 0


def test_trava_tomada_por_outro_processo_continua_sendo_vista(owner, tmp_path):
    process = owner("trata")
    assert open_screen._owner(tmp_path / "lock") == process.pid
    assert open_screen.lock_in_use(tmp_path / "lock") is True
    process.kill()
    process.communicate()
    assert open_screen.lock_in_use(tmp_path / "lock") is False
    assert open_screen._owner(tmp_path / "lock") is None


def test_trava_tomada_neste_processo_tambem_e_vista(tmp_path):
    lock = tmp_path / "lock"
    with open(lock, "w") as held:
        assert open_screen.lock_in_use(lock) is False
        fcntl.flock(held, fcntl.LOCK_EX)
        assert open_screen.lock_in_use(lock) is True
        fcntl.flock(held, fcntl.LOCK_UN)
        assert open_screen.lock_in_use(lock) is False
    assert open_screen.lock_in_use(tmp_path / "inexistente") is False
