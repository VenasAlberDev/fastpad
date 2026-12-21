"""Campo de texto."""
from __future__ import annotations

from ..gtk import Gtk
from .component import Component, on_focus_moved


class TextField(Component, Gtk.Entry):
    """`on_confirm` recebe o campo; serve para o botão A e para o Enter."""

    def __init__(self, text="", placeholder="", on_confirm=None, size=(-1, 48)):
        super().__init__(text=text, placeholder_text=placeholder)
        self.dress(size=size)
        self._on_confirm = on_confirm
        self.connect("activate", lambda _field: self.confirm())
        on_focus_moved(self, self._drop_selection)

    def confirm(self):
        if self._on_confirm is not None:
            self._on_confirm(self)

    def _drop_selection(self, focus):
        """O GTK mantém o texto selecionado (azul) no campo que perdeu o foco."""
        if focus is not self and self.get_selection_bounds():
            self.select_region(-1, -1)
