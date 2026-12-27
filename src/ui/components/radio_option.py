"""Opção de um grupo em que só uma vale."""
from __future__ import annotations

from system.sounds import PLAYER

from ..gtk import Gtk
from .component import Component, clicked_by_mouse


class RadioOption(Component, Gtk.RadioButton):
    """`group`: outra opção do mesmo grupo, ou None na primeira. `on_toggle` recebe cada opção que mudou."""
    STYLE = "behavior-option"

    def __init__(self, label=None, group=None, on_toggle=None):
        super().__init__(label=label)
        self.dress()
        if group is not None:
            self.join_group(group)
        self._confirming = False
        self.connect("toggled", self._sound)
        if on_toggle is not None:
            self.connect("toggled", on_toggle)

    def confirm(self):
        self._confirming = True
        try:
            self.set_active(True)
        finally:
            self._confirming = False

    def _sound(self, *_args):
        """Só quando a pessoa escolhe: montar a tela também passa por aqui."""
        if self.get_active() and (self._confirming or clicked_by_mouse(self)):
            PLAYER.play("check_on")
