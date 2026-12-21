"""Campo de atalho: o atalho escolhido, "Remover" e o aviso de conflito."""
from __future__ import annotations

from i18n import _

from ..common.dialogs import UI_GAP_S, UI_GAP_XS
from ..gtk import Gtk
from .button import Button


class ShortcutField(Gtk.Box):
    """Só a parte visual: quem usa diz o que mostrar (`show_shortcut`) e o que fazer nos dois botões."""

    def __init__(self, on_choose, on_clear):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
        self.title = Gtk.Label(label="", xalign=0)
        self.pack_start(self.title, False, False, 0)
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
        self.choose = Button("", on_choose, size=(-1, 48))
        self.clear = Button(_("Remove"), on_clear)
        line.pack_start(self.choose, True, True, 0)
        line.pack_start(self.clear, False, False, 0)
        self.pack_start(line, False, False, 0)
        self.warning = Gtk.Label(label="", xalign=0)
        self.warning.get_style_context().add_class("help-text")
        self.warning.set_line_wrap(True)
        self.warning.set_no_show_all(True)
        self.pack_start(self.warning, False, False, 0)

    def show_shortcut(self, title, text, can_clear, warning=""):
        self.title.set_text(title)
        if self.choose.get_label() != text:
            self.choose.set_label(text)
        if not can_clear and self.clear.is_focus():
            self.choose.grab_focus()
        self.clear.set_sensitive(can_clear)
        self.warning.set_text(warning)
        self.warning.set_visible(bool(warning))
