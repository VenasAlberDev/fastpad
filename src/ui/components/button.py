"""Botões: o comum e o que fica apertado."""
from __future__ import annotations

from system.sounds import PLAYER

from ..gtk import Gtk
from .component import Component, clicked_by_mouse


class Button(Component, Gtk.Button):
    """Sem `label`, o conteúdo (imagem, célula) é posto com `add`. `on_click` recebe o botão. `focusable=False`: só mouse, ou tela que
    cuida da própria seleção (Launcher).

    `sound`: o de apertar. É do botão: toca sempre, antes da ação e sem saber o que ela fará; a ação só pede o som do que
    resultou. None para o que tem a forma de botão mas é item de uma lista, com o som de escolher."""
    sound = "press"

    def __init__(self, label=None, on_click=None, style="", size=None, tooltip=None, focusable=True):
        super().__init__(label=label)
        self.dress(style, size, tooltip)
        self.set_can_focus(focusable)
        self.connect("clicked", lambda _button: PLAYER.play(self.sound))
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
        # Mudar o valor pelo código também emite "clicked": só soa se foi a pessoa.
        self.connect("clicked", lambda _button: PLAYER.play("press" if clicked_by_mouse(self) else None))

    def confirm(self):
        PLAYER.play("press")
        self.clicked()
