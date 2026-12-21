"""Atalho global do controle com uma tela aberta: o que cada botão faz (regra pura, comum aos dois programas)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from input.gamepad import PadShortcut  # noqa: E402

A, LB, RB, SELECT, START, HOME, HOMEPAGE = 304, 310, 311, 314, 315, 316, 172


def results(*codes, combo=()):
    shortcut = PadShortcut()
    return [shortcut.press(code, DEFAULT_BUTTON_MAPPING, combo) for code in codes]


@pytest.mark.parametrize("combo, codes, expected", [
    ((), (START, SELECT, HOME), ["defer", "defer", "fire"]),
    ((), (HOMEPAGE, START, SELECT), ["hold", "defer", "fire"]),
    ((), (A, LB), ["free", "free"]),
    ([A, LB], (A, LB), ["free", "fire"]),
    ([A, LB], (START, SELECT, HOME), ["free", "free", "free"]),
    ([A, LB, RB], (LB, A, RB), ["free", "hold", "fire"]),
    ([START, SELECT], (START, SELECT), ["defer", "fire"]),
    ([HOME, A], (HOMEPAGE, A), ["hold", "fire"]),
])
def test_cada_aperto(combo, codes, expected):
    assert results(*codes, combo=combo) == expected


def test_soltar_um_botao_desfaz_o_atalho_e_refazer_dispara_de_novo():
    shortcut = PadShortcut()
    press = lambda code: shortcut.press(code, DEFAULT_BUTTON_MAPPING)  # noqa: E731
    assert [press(code) for code in (START, SELECT, HOME)][-1] == "fire"
    shortcut.release(START)
    assert press(A) == "free"
    assert press(START) == "fire"
    shortcut.reset()
    assert press(HOME) == "hold"


def test_botao_remapeado():
    mapping = dict(DEFAULT_BUTTON_MAPPING, start=RB)
    shortcut = PadShortcut()
    assert [shortcut.press(code, mapping) for code in (START, RB, SELECT, HOME)] == ["free", "defer", "defer", "fire"]
