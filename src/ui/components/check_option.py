"""Opção de marcar."""
from __future__ import annotations

from system.sounds import PLAYER

from ..gtk import Gtk
from .component import Component, clicked_by_mouse


class CheckOption(Component, Gtk.CheckButton):
    """`on_toggle` recebe a opção, já com o novo valor."""
    STYLE = "behavior-option"

    def __init__(self, label=None, active=False, on_toggle=None, tooltip=None):
        super().__init__(label=label, active=active)
        self.dress(tooltip=tooltip)
        self._confirming = False
        self.connect("toggled", self._sound)
        if on_toggle is not None:
            self.connect("toggled", on_toggle)

    def confirm(self):
        self._confirming = True
        try:
            self.set_active(not self.get_active())
        finally:
            self._confirming = False

    def _sound(self, *_args):
        """Só quando a pessoa muda: montar a tela também passa por aqui."""
        if self._confirming or clicked_by_mouse(self):
            PLAYER.play("check_on" if self.get_active() else "check_off")
