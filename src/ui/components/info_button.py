"""O "i" ao lado de uma opção: a explicação aparece com o mouse em cima ou com o item em foco."""
from __future__ import annotations

from ..gtk import Gtk
from .button import Button
from .component import on_focus_moved

TEXT_WIDTH = 46         # caracteres por linha


class InfoButton(Button):
    """Um balão próprio, e não a dica do GTK: ela é desligada com o controle em uso."""
    STYLE = "info-button"
    sound = None            # não faz nada além de mostrar o que o foco já mostrou

    def __init__(self, text=""):
        super().__init__(on_click=lambda _button: self._show())
        self.add(Gtk.Image.new_from_icon_name("dialog-information-symbolic", Gtk.IconSize.BUTTON))
        self.get_accessible().set_name(text)
        self._pointed = self._focused = False
        label = Gtk.Label(label=text, xalign=0)
        label.get_style_context().add_class("help-text")
        label.set_line_wrap(True)
        label.set_max_width_chars(TEXT_WIDTH)
        label.show()
        self.popover = Gtk.Popover.new(self)
        self.popover.set_modal(False)                       # só informa: não toma o foco nem as teclas
        self.popover.set_position(Gtk.PositionType.TOP)
        self.popover.get_style_context().add_class("info-popover")
        self.popover.add(label)
        self.connect("enter-notify-event", lambda *_args: self._point(True))
        self.connect("leave-notify-event", lambda *_args: self._point(False))
        self.connect("unmap", lambda *_args: self._forget())
        on_focus_moved(self, self._focus_moved)

    def _show(self):
        self.popover.popup()

    def _update(self):
        if self._pointed or self._focused:
            self._show()
        else:
            self.popover.popdown()

    def _point(self, inside):
        self._pointed = inside
        self._update()
        return False

    def _focus_moved(self, focus):
        self._focused = focus is self
        self._update()

    def _forget(self):
        """Escondido, o GTK não avisa que o mouse saiu."""
        self._pointed = self._focused = False
        self.popover.hide()
