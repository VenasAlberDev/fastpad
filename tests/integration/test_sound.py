"""Volume pelo `pactl`, sempre um de mentira, e o envio só do último valor."""
from __future__ import annotations

import threading

import pytest

from fake_muffin import wait_for
from system import sound
from system.latest_value import LatestValue

STEREO = "Volume: front-left: 42598 /  65% / -11.23 dB,   front-right: 45875 /  70% / -9.29 dB\n        balance 0.07\n"


@pytest.fixture
def pactl(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    folder.mkdir()
    program = folder / "pactl"

    def install(volume=STEREO, mute="Mute: no", code=0):
        (tmp_path / "volume").write_text(volume)
        program.write_text(f'#!/bin/sh\necho "$@" >> {tmp_path}/calls\ncase "$1" in\n'
                           f'get-sink-volume) /bin/cat {tmp_path}/volume;;\nget-sink-mute) echo "{mute}";;\nesac\nexit {code}\n')
        program.chmod(0o755)
        return lambda: (tmp_path / "calls").read_text().splitlines()
    monkeypatch.setenv("PATH", str(folder))
    return install


def test_le_o_canal_mais_alto_e_o_mudo(pactl):
    pactl()
    assert sound.read() == sound.Level(70, False)
    pactl(mute="Mute: yes")
    assert sound.read() == sound.Level(70, True)


def test_sem_pactl_ou_sem_saida_nao_ha_volume(pactl):
    assert sound.read() is None and not sound.write(10)
    pactl(volume="", code=1)
    assert sound.read() is None and not sound.write(10)


def test_mudar_respeita_os_limites_e_devolve_o_som(pactl):
    calls = pactl()
    assert sound.write(500) and sound.write(-3) and sound.set_muted(True)
    assert calls() == ["set-sink-volume @DEFAULT_SINK@ 150%", "set-sink-mute @DEFAULT_SINK@ 0",
                       "set-sink-volume @DEFAULT_SINK@ 0%", "set-sink-mute @DEFAULT_SINK@ 0",
                       "set-sink-mute @DEFAULT_SINK@ 1"]


def test_so_o_ultimo_valor_pedido_durante_uma_escrita_e_enviado():
    sent, first, free = [], threading.Event(), threading.Event()

    def slow(value):
        sent.append(value)
        first.set()
        free.wait(5)
    latest = LatestValue(slow)
    latest.send(1)
    assert first.wait(5)
    for value in (2, 3, 4):
        latest.send(value)
    free.set()
    assert wait_for(lambda: sent == [1, 4] and not latest.busy)


def test_tirar_o_som_logo_depois_de_mudar_o_volume_vale(pactl):
    calls = pactl()
    writer = LatestValue(sound.send, sound.merge)
    for change in (sound.Change(30, False), sound.Change(40, False), sound.Change(None, True)):
        writer.send(change)
    assert wait_for(lambda: not writer.busy)
    assert calls()[-2:] == ["set-sink-volume @DEFAULT_SINK@ 40%", "set-sink-mute @DEFAULT_SINK@ 1"]
    writer.send(sound.Change(None, False))
    assert wait_for(lambda: not writer.busy)
    assert calls()[-1] == "set-sink-mute @DEFAULT_SINK@ 0" and "40%" in calls()[-3], "só o mudo muda"
