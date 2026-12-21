"""Opção de marcar."""
from __future__ import annotations

from ..gtk import Gtk
from .component import Component


class CheckOption(Component, Gtk.CheckButton):
    """`on_toggle` recebe a opção, já com o novo valor."""
    STYLE = "behavior-option"

    def __init__(self, label=None, active=False, on_toggle=None, tooltip=None):
        super().__init__(label=label, active=active)
        self.dress(tooltip=tooltip)
        if on_toggle is not None:
            self.connect("toggled", on_toggle)

    def confirm(self):
        self.set_active(not self.get_active())
