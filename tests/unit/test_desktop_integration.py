"""Escolha da integração do desktop e conflito de atalhos dentro e fora do Cinnamon."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from system import desktop  # noqa: E402
from system.desktop import cinnamon, shortcuts  # noqa: E402

CTRL, ALT, KEY_T, KEY_C, KEY_TAB = 29, 56, 20, 46, 15
NAMES = {KEY_T: "t", KEY_C: "c", KEY_TAB: "tab"}


@pytest.mark.parametrize("environ, expected", [
    ({"XDG_CURRENT_DESKTOP": "X-Cinnamon"}, "cinnamon"),
    ({"XDG_SESSION_DESKTOP": "cinnamon"}, "cinnamon"),
    ({"DESKTOP_SESSION": "cinnamon2d"}, "cinnamon"),
    ({}, "cinnamon"),
    ({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, "unknown"),
    ({"XDG_CURRENT_DESKTOP": "KDE", "DESKTOP_SESSION": "cinnamon"}, "unknown"),
])
def test_detects_the_session_desktop(environ, expected):
    assert desktop.detect(environ).name == expected


def test_outside_cinnamon_nothing_is_read_and_no_system_conflict_is_reported(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("não deveria ler o gsettings")

    monkeypatch.setattr(cinnamon.subprocess, "run", forbidden)
    other = desktop.detect({"XDG_CURRENT_DESKTOP": "KDE"})
    assert shortcuts.find_conflict([CTRL, ALT, KEY_T], NAMES.get, other.shortcuts()) is None
    assert shortcuts.find_conflict([ALT, KEY_TAB], NAMES.get, other.shortcuts()) is None


def test_application_shortcuts_are_refused_on_any_desktop():
    assert "copiar" in shortcuts.find_conflict([CTRL, KEY_C], NAMES.get, desktop.UnknownDesktop().shortcuts())


def test_cinnamon_reads_the_system_once_and_the_system_wins_over_the_table():
    reads = []
    current = cinnamon.CinnamonDesktop(lambda: reads.append(1) or {"ctrl+alt+t": "atalho do sistema (meu)"})
    assert reads == []
    for _ in range(2):
        assert "(meu)" in shortcuts.find_conflict([CTRL, ALT, KEY_T], NAMES.get, current.shortcuts())
        assert "janela" in shortcuts.find_conflict([ALT, KEY_TAB], NAMES.get, current.shortcuts())
    assert reads == [1]
