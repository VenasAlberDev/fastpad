"""Legenda dos botões do controle, com o desenho de cada um em SVG."""
from __future__ import annotations

from i18n import _
from ..gtk import Gtk

FAMILIES = ("xbox", "playstation")


def hint_texts(revealed=False):
    """Ação (`input.password_keys.BUTTONS`) -> o que a legenda diz."""
    return {"move": _("Navigate"), "select": _("Select"), "erase": _("Delete"),
            "reveal": _("Hide") if revealed else _("Show"),
            "shift": _("Shift"), "page": _("Keyboard"), "enter": _("Log in")}


class ButtonHints(Gtk.Box):
    """`buttons`: posição do botão no controle -> ação, na ordem da tela."""

    def __init__(self, scale, buttons):
        super().__init__(spacing=scale(38), halign=Gtk.Align.CENTER)
        self.scale, self.buttons, self.family = scale, buttons, None
        self.get_style_context().add_class("hints")

    def show_for(self, family, revealed=False):
        if self.family != family:
            self.family = family
            self._build()
        self.reveal.set_visible_child_name("hide" if revealed else "show")

    def _build(self):
        for old in self.get_children():
            old.destroy()
        texts = hint_texts()
        for position, action in self.buttons.items():
            text = Gtk.Label(label=texts[action])
            if action == "reveal":
                # Os dois textos ocupam o lugar do maior: trocar um pelo outro não mexe nas legendas ao lado.
                self.reveal = Gtk.Stack()
                self.reveal.add_named(text, "show")
                self.reveal.add_named(Gtk.Label(label=hint_texts(revealed=True)[action]), "hide")
                for label in self.reveal.get_children():
                    label.set_halign(Gtk.Align.START)
                text = self.reveal
            hint = Gtk.Box(spacing=self.scale(12))
            hint.pack_start(self.scale.icon(f"buttons/{self.family}/{position}", 40), False, False, 0)
            hint.pack_start(text, False, False, 0)
            self.pack_start(hint, False, False, 0)
        self.show_all()
