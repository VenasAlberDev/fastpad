"""O teclado físico na tela de login: usá-lo esconde o teclado da tela, seja qual for a tecla."""
from __future__ import annotations

import types

import pytest

import gui_support

gui_support.bootstrap()

from ui.gtk import Gdk, Gtk  # noqa: E402
from ui.login.physical_keyboard import ScreenKeyboard  # noqa: E402
from ui.login.screen import LoginScreen, Person  # noqa: E402


@pytest.fixture
def keyboard():
    actions, window = [], Gtk.OffscreenWindow()
    screen = LoginScreen(1920, 1080, lambda *action: actions.append(action))
    window.add(screen)
    screen.update(people=(Person("Ana"),), session="Cinnamon", family="xbox")
    window.show_all()
    settle()
    keyboard = ScreenKeyboard(screen, window)
    keyboard.actions = actions
    yield keyboard
    window.destroy()


def settle():
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def press(keyboard, key):
    keyboard.press(None, types.SimpleNamespace(keyval=key))


@pytest.mark.parametrize("key", [Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_BackSpace])
def test_as_setas_e_o_apagar_tambem_escondem_o_teclado_da_tela(keyboard, key):
    press(keyboard, key)
    assert not keyboard.screen.state.family


def test_depois_de_esconder_as_setas_andam_pelos_cantos(keyboard):
    press(keyboard, Gdk.KEY_Right)
    assert keyboard.screen.selected in ("session", "power")
    press(keyboard, Gdk.KEY_Return)
    assert keyboard.actions in ([("session", None)], [("power", None)])


def test_as_setas_numa_lista_continuam_nela(keyboard):
    keyboard.screen.update(choices=("Suspender", "Desligar"), choices_title="Desligar")
    settle()
    press(keyboard, Gdk.KEY_Down)
    press(keyboard, Gdk.KEY_Return)
    assert keyboard.actions == [("choice", 1)]
