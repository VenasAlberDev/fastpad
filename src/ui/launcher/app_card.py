"""Cartão de um aplicativo na tela do Launcher."""
from __future__ import annotations

from ..components.button import Button
from ..gtk import Gtk


class AppCard(Button):
    """Ícone, nome e estados do cartão. Posição, animação e cores tiradas do ícone são de quem o mostra."""
    sound = None        # escolher o cartão tem o som do que ele faz: perguntar, abrir ou trazer para a frente

    def __init__(self, index, name, icon, on_click, size, icon_size=78):
        super().__init__(on_click=on_click, style="app-card", size=size, focusable=False)
        self.app_name = name
        self.get_style_context().add_class(f"card-{index}")         # as cores do ícone dele, em picker.py
        self.set_relief(Gtk.ReliefStyle.NONE)
        icon.set_pixel_size(icon_size)
        self.name_label = Gtk.Label(label=name)
        self.name_label.set_line_wrap(True)
        self.name_label.set_max_width_chars(18)
        self.name_label.set_justify(Gtk.Justification.CENTER)
        self.name_label.get_style_context().add_class(f"app-label-{index}")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_halign(Gtk.Align.CENTER)
        content.set_valign(Gtk.Align.CENTER)
        content.pack_start(icon, False, False, 0)
        content.pack_start(self.name_label, False, False, 0)
        self.add(content)

    def _set_class(self, name, present):
        context = self.get_style_context()
        (context.add_class if present else context.remove_class)(name)

    def set_selected(self, selected):
        self._set_class("selected", selected)

    def set_running(self, running):
        self._set_class("running", running)

    def show_status(self, text=None, state=None):
        """`state`: "closing" ou "closed". Sem argumentos, volta ao nome do aplicativo."""
        for name in ("closing", "closed"):
            self._set_class(name, name == state)
        self.name_label.set_text(self.app_name if text is None else text)
