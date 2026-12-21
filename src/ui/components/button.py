"""Botões: o comum e o que fica apertado."""
from __future__ import annotations

from ..gtk import Gtk
from .component import Component


class Button(Component, Gtk.Button):
    """Sem `label`, o conteúdo (imagem, célula) é posto com `add`. `on_click` recebe o botão. `focusable=False`: só mouse, ou tela que
    cuida da própria seleção (Launcher)."""

    def __init__(self, label=None, on_click=None, style="", size=None, tooltip=None, focusable=True):
        super().__init__(label=label)
        self.dress(style, size, tooltip)
        self.set_can_focus(focusable)
        if on_click is not None:
            self.connect("clicked", on_click)

    def confirm(self):
        self.clicked()


class ToggleButton(Component, Gtk.ToggleButton):
    """`on_toggle` recebe o botão, já com o novo valor."""

    def __init__(self, label=None, active=False, on_toggle=None, style="", size=None, tooltip=None):
        super().__init__(label=label, active=active)
        self.dress(style, size, tooltip)
        if on_toggle is not None:
            self.connect("toggled", on_toggle)

    def confirm(self):
        self.clicked()
