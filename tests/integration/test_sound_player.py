"""`system/sounds.py`: fila, descarte, falhas em silêncio e espera do último som, com uma biblioteca falsa; e a
libcanberra de verdade sem saída de áudio."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from input import sounds as rules  # noqa: E402
from system.sounds import RETRY_SECONDS, SoundPlayer  # noqa: E402

ON = {"sounds_enabled": True, "sounds_volume": 50}


class Library:
    """Faz o papel da `Canberra`. `failures`: quantos pedidos ainda recusar; `finish`: o som acaba na hora."""
    def __init__(self, failures=0, finish=True, missing=False):
        self.failures, self.finish, self.missing = failures, finish, missing
        self.played, self.numbers, self.opened, self.closed = [], [], 0, 0
        self.gate = threading.Event()
        self.gate.set()

    def __call__(self, on_finished):
        self.opened += 1
        if self.missing:
            raise OSError("libcanberra.so.0: cannot open shared object file")
        self.on_finished = on_finished
        return self

    def play(self, number, path, volume):
        self.gate.wait(5)
        if self.failures:
            self.failures -= 1
            raise OSError("Disconnected")
        self.played.append((path.stem, volume))
        self.numbers.append(number)
        if self.finish:
            self.on_finished(number)

    def close(self):
        self.closed += 1


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def player(library, config=ON, clock=time.monotonic):
    made = SoundPlayer(library, clock)
    made.configure(config)
    return made


def names(library):
    return [event for event, _volume in library.played]


def test_toca_o_arquivo_do_evento_no_volume_escolhido():
    library = Library()
    sound = player(library)
    sound.play("app_open")
    assert sound.drain(5)
    assert library.played == [("app_open", -18)]


def test_trocar_a_configuracao_vale_no_proximo_som():
    library = Library()
    sound = player(library)
    sound.play("select")
    sound.configure({"sounds_enabled": True, "sounds_volume": 100})
    sound.play("back")
    sound.configure({"sounds_enabled": False})
    sound.play("error")
    assert sound.drain(5)
    assert library.played == [("select", -18), ("back", 0)]


def test_desligado_sem_configurar_ou_sem_evento_nem_abre_a_biblioteca():
    library = Library()
    SoundPlayer(library).play("select")
    player(library, {**ON, "sounds_enabled": False}).play("select")
    sound = player(library)
    sound.play(None)
    assert sound.drain(5) and library.opened == 0


def test_navegacao_atrasada_e_descartada_e_o_resto_toca():
    library, clock = Library(), Clock()
    sound = player(library, clock=clock)
    library.gate.clear()
    sound.play("select")                        # prende a thread
    while not library.opened:
        time.sleep(0.001)
    for event in ("navigate_down", "navigate_side", "app_close"):
        sound.play(event)
    clock.now += rules.LATE_SECONDS + 0.01
    sound.play("navigate_up")                   # pedido agora: não está atrasado
    library.gate.set()
    assert sound.drain(5)
    assert names(library) == ["select", "app_close", "navigate_up"]


def test_play_volta_na_hora_com_a_biblioteca_presa():
    library = Library()
    library.gate.clear()
    sound = player(library)
    started = time.monotonic()
    for _ in range(20):
        sound.play("click")
    assert time.monotonic() - started < 0.5
    assert not sound.drain(0.05)
    library.gate.set()
    assert sound.drain(5) and len(library.played) == 20


def test_servidor_reiniciado_recria_o_contexto_e_toca():
    library = Library(failures=1)
    sound = player(library)
    sound.play("error")
    assert sound.drain(5)
    assert (names(library), library.opened, library.closed) == (["error"], 2, 1)


@pytest.mark.parametrize("broken", [{"missing": True}, {"failures": 1000}])
def test_sem_som_fica_em_silencio_com_um_aviso_e_tenta_de_novo_depois(broken, caplog):
    library, clock = Library(**broken), Clock()
    sound = player(library, clock=clock)
    for _ in range(5):
        sound.play("select")
    assert sound.drain(5)
    assert library.opened == 2 and library.played == []
    assert len([each for each in caplog.records if each.levelname == "WARNING"]) == 1
    library.missing, library.failures = False, 0
    clock.now += RETRY_SECONDS + 1
    sound.play("back")
    assert sound.drain(5) and names(library) == ["back"]


def test_arquivo_que_falta_nao_cala_os_outros(caplog):
    library = Library()
    sound = player(library)
    sound.play("nao_existe")
    sound.play("select")
    assert sound.drain(5) and names(library) == ["select"]
    assert "nao_existe.ogg" in caplog.text


def test_drain_espera_o_som_acabar():
    library = Library(finish=False)
    sound = player(library)
    sound.play("launcher_close")
    assert not sound.drain(0.05)
    assert names(library) == ["launcher_close"]
    library.on_finished(library.numbers[0])
    assert sound.drain(5)


def test_biblioteca_de_verdade_sem_saida_de_audio_fica_em_silencio():
    """As funções da libcanberra são chamadas mesmo; sem uma saída que exista, o erro dela vira um aviso só.

    Que ela aceita o volume no idioma do sistema não dá para conferir sem um servidor de áudio: ver
    `test_sound_rules.py` (dB inteiros)."""
    try:
        ctypes.CDLL("libcanberra.so.0")
    except OSError:
        pytest.skip("sem a libcanberra")
    code = """
import logging
logging.basicConfig(level=logging.WARNING, format="%(message)s")
from system.sounds import SoundPlayer
sound = SoundPlayer(); sound.configure({"sounds_volume": 60})
sound.play("app_open"); sound.play("error")
print(sound.drain(10))
"""
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "src", capture_output=True, text=True, timeout=30,
                         env={**os.environ, "CANBERRA_DRIVER": "nenhum"})
    assert out.returncode == 0 and out.stdout.split() == ["True"]
    assert out.stderr.splitlines() == [
        f"Sounds unavailable (No such driver); trying again in {RETRY_SECONDS} s"]


def test_o_som_comum_so_toca_se_a_acao_nao_pediu_outro():
    library = Library()
    sounds = player(library)
    with sounds.otherwise("select"):
        pass
    with sounds.otherwise("select"):
        sounds.play("window_open")
    sounds.configure({**ON, "sounds_enabled": False})
    with sounds.otherwise("select"):
        sounds.play("error")
    assert sounds.drain(5)
    assert [event for event, _volume in library.played] == ["select", "window_open"]


@pytest.mark.parametrize("present, tag", [(True, "[OK]"), (False, "[")])
def test_o_diagnostico_diz_se_ha_som(monkeypatch, capsys, present, tag):
    diagnostics = pytest.importorskip("diagnostics")
    monkeypatch.setattr(diagnostics, "library_available", lambda: present)
    monkeypatch.setattr(diagnostics.evdev, "list_devices", lambda: [])
    diagnostics.run_diagnostics()
    [line] = [line for line in capsys.readouterr().out.splitlines() if "libcanberra" in line]
    assert line.startswith(tag) and line.startswith("[OK]") is present
