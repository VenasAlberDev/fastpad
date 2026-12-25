"""Regras puras dos sons: volume, descarte do que atrasou e o som de cada passagem de tela."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from input import sounds  # noqa: E402


@pytest.mark.parametrize("value, expected", [
    (60, 60), ("35", 35), (0, 10), (-5, 10), (400, 100), (None, 85), ("alto", 85), (float("inf"), 85),
])
def test_volume_fica_na_faixa_da_barra(value, expected):
    assert sounds.normalize_volume(value) == expected


def test_volume_em_db_e_o_da_curva_do_sistema():
    assert sounds.volume_db(100) == 0
    assert sounds.volume_db(50) == -18
    levels = [sounds.volume_db(percent) for percent in range(10, 101, 10)]
    assert levels == sorted(set(levels)) and levels[0] == -60
    assert all(str(level).lstrip("-").isdigit() for level in levels), "com decimal, a libcanberra recusa em pt_BR"


def test_so_a_navegacao_atrasada_e_descartada():
    late = sounds.LATE_SECONDS + 0.01
    dropped = {event for event in sounds.EVENTS if sounds.too_late(event, late)}
    assert dropped == {"navigate_up", "navigate_down", "navigate_side", "item_up", "item_down", "item_side", "scroll"}
    assert not any(sounds.too_late(event, 0.01) for event in sounds.EVENTS)


def test_som_de_cada_direcao():
    for to_app, kind in ((True, "navigate"), (False, "item")):
        assert [sounds.navigation_event(each, to_app) for each in ("up", "down", "left", "right")] == [
            f"{kind}_up", f"{kind}_down", f"{kind}_side", f"{kind}_side"]


def test_uma_transicao_tem_um_som_so():
    assert sounds.launcher_event(opening=True) == "launcher_open"
    assert sounds.launcher_event(opening=False) == "launcher_close"
    for other in ("app", "settings", "mouse"):
        assert sounds.launcher_event(True, other) is None and sounds.launcher_event(False, other) is None


def test_janelas_fechadas_juntas_soam_uma_vez():
    assert sounds.doubled("window_close", "window_close", 0.02)
    assert sounds.doubled("launcher_close", "window_close", 0.02), "o diálogo e as Configurações, pelo atalho global"
    assert not sounds.doubled("window_close", "window_close", 0.5)
    assert not sounds.doubled("click", "click", 0.02), "digitar depressa soa a cada tecla"
    assert not sounds.doubled("window_close", "window_open", 0.02)
