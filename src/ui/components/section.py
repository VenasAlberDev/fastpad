"""Seção: um bloco da página, com moldura e título."""
from __future__ import annotations

from ..common.dialogs import UI_GAP_M
from ..gtk import Gtk
from .component import contains, on_focus_moved


class Section(Gtk.Box):
    """`corner` fica à direita do título. A moldura acende quando o foco está em qualquer item dela."""
    STYLE = "settings-section"

    def __init__(self, title, corner=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        self.get_style_context().add_class(self.STYLE)
        self.title = Gtk.Label(label=title, xalign=0)
        self.title.get_style_context().add_class("settings-title")
        if corner is None:
            self.pack_start(self.title, False, False, 0)
        else:
            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_M)
            header.pack_start(self.title, True, True, 0)
            header.pack_end(corner, False, False, 0)
            self.pack_start(header, False, False, 0)
        on_focus_moved(self, self._light)

    def _light(self, focus):
        context = self.get_style_context()
        if contains(self, focus):
            context.add_class("focused")
        else:
            context.remove_class("focused")
