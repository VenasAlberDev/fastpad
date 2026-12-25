"""Base dos componentes."""
from __future__ import annotations

from ..gtk import Gdk, Gtk


class Component:
    """O que todo item das telas tem, junto do widget do GTK: `class Button(Component, Gtk.Button)`.

    Continua sendo o widget: para o CSS, para a navegação e para os leitores de tela nada muda.
    """
    STYLE = ""          # classe de CSS de todo item deste tipo

    def dress(self, style="", size=None, tooltip=None):
        """Classes do tipo e da variação, tamanho mínimo e dica."""
        for name in (self.STYLE, style):
            if name:
                self.get_style_context().add_class(name)
        if size is not None:
            self.set_size_request(*size)
        if tooltip is not None:
            self.set_tooltip_text(tooltip)

    def confirm(self):
        """O que o botão A do controle, o Enter e o espaço fazem com o item em foco."""
        raise NotImplementedError(f"{type(self).__name__} não diz o que confirmar faz")

    def adjust(self, _direction):
        """Uma direção com o item em foco: True se ele a usou para mudar o próprio valor, e o foco então fica nele."""
        return False


def clicked_by_mouse(widget):
    """A pessoa está clicando neste item, e não o código mudando o valor dele: o GTK emite os mesmos sinais nos dois."""
    event = Gtk.get_current_event()
    return (event is not None and event.type in (Gdk.EventType.BUTTON_RELEASE, Gdk.EventType.TOUCH_END)
            and Gtk.get_event_widget(event) is widget)


def contains(widget, focus):
    """`focus` é o `widget` ou está dentro dele."""
    return focus is not None and (focus is widget or focus.is_ancestor(widget))


def on_focus_moved(widget, callback):
    """Chama `callback(item em foco ou None)` quando o foco muda na janela em que o `widget` estiver."""
    window, handler = None, 0

    def follow(*_args):
        nonlocal window, handler
        top = widget.get_toplevel()
        top = top if isinstance(top, Gtk.Window) else None
        if top is window:
            return
        if window is not None:
            window.disconnect(handler)
        window = top
        if window is not None:
            handler = window.connect("set-focus", lambda _window, focus: callback(focus))
    widget.connect("hierarchy-changed", follow)
    follow()
