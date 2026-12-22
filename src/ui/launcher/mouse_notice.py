"""Aviso curto do modo mouse: aparece sobre qualquer programa, some sozinho, não toma o foco e deixa o clique passar."""
from __future__ import annotations

import cairo

from i18n import _
from ui.common import theme, timers
from ui.gtk import Gdk, GLib, Gtk

SHOWN_MS = 1800
SHOWN_ERROR_MS = 5000
BOTTOM_MARGIN = 90


def notice_text(event, detail=""):
    texts = {
        "on": _("Mouse mode on"),
        "off": _("Mouse mode off"),
        "lost": _("Mouse mode off: the controller was disconnected"),
        "blocked": _("Close the FastPad window to use mouse mode"),
        "busy": _("Mouse mode did not start: another program is holding the controller"),
        "failed": _("Mouse mode stopped: {reason}").format(reason=detail),
    }
    return texts[event]


class MouseNotice:
    """Uma janela só, reaproveitada: o aviso novo troca o anterior."""

    def __init__(self):
        # POPUP não passa pelo gerenciador de janelas: nunca recebe o foco nem entra na barra ou no Alt+Tab.
        self.window = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.window.set_accept_focus(False)
        self.window.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        self.window.set_app_paintable(True)
        visual = self.window.get_screen().get_rgba_visual()
        if visual is not None:
            self.window.set_visual(visual)
        self.label = Gtk.Label()
        self._source = None
        provider = theme.load("launcher")
        for widget, name in ((self.window, "mouse-notice-window"), (self.label, "mouse-notice")):
            context = widget.get_style_context()
            context.add_class(name)
            if provider is not None:
                context.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.window.add(self.label)
        # O GTK refaz a região de entrada ao mostrar e ao redimensionar a janela: a nossa vale se vier depois.
        self.window.connect("map", self._let_clicks_through)
        self.window.connect_after("size-allocate", self._let_clicks_through)

    @staticmethod
    def _let_clicks_through(window, *_args):
        if window.get_mapped():
            window.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

    def show(self, text, milliseconds=SHOWN_MS):
        self._source = timers.cancel(self._source)
        self.label.set_text(text)
        self.window.resize(1, 1)
        self._place()
        self.window.show_all()
        self._source = GLib.timeout_add(milliseconds, self.hide)

    def hide(self):
        self._source = None
        self.window.hide()
        return GLib.SOURCE_REMOVE

    def _place(self):
        """No centro da parte de baixo do monitor em que está o ponteiro."""
        display = self.window.get_display()
        _screen, x, y = display.get_default_seat().get_pointer().get_position()
        area = display.get_monitor_at_point(x, y).get_geometry()
        self.label.show()
        size = self.window.get_preferred_size()[1]
        self.window.move(area.x + (area.width - size.width) // 2, area.y + area.height - size.height - BOTTOM_MARGIN)


_notice = None


def show_mouse_notice(event, detail=""):
    global _notice
    if _notice is None:
        _notice = MouseNotice()
    _notice.show(notice_text(event, detail), SHOWN_MS if event in ("on", "off") else SHOWN_ERROR_MS)
    return GLib.SOURCE_REMOVE
