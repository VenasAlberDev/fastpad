"""Ponteiro do mouse: some quando o controle é usado e volta com o uso real do mouse.

Trocar só o desenho do cursor não basta: o ponteiro continua sobre algum item, que se acende e mostra a descrição.
Por isso, enquanto some, uma película invisível cobre cada janela e recebe o mouse no lugar dos itens.
"""
from __future__ import annotations

import logging

from ..gtk import Gdk, GLib, Gtk

LOG = logging.getLogger("fastpad")
SHIELD_EVENTS = (Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK
                 | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.TOUCH_MASK)


class PointerVisibility:
    """Visibilidade do ponteiro numa janela e nas que ela abre (`follow`).

    `may_hide()` diz se ainda vale esconder (a tela não está fechando); `may_change()`, se a janela ainda
    pode ser tocada quando a mudança for aplicada. Com o ponteiro escondido, `on_motion(widget, evento)` recebe
    o movimento do mouse e decide se é real; `on_use()` é chamado no clique e na roda, que só trazem o ponteiro de volta.
    """

    def __init__(self, window, may_hide, may_change=lambda: True, on_motion=None, on_use=None):
        self.may_hide = may_hide
        self.may_change = may_change
        self.on_motion = on_motion
        self.on_use = on_use
        self.hidden = False
        self.hide_queued = False
        self.windows = []
        self.shields = {}           # janela -> Shield
        # Dono das películas: fora da janela, para o GTK não procurar nela a descrição do item sob o ponteiro.
        self.receiver = Gtk.Invisible()
        self._listen(self.receiver)
        self.follow(window)
        window.connect("destroy", self._on_screen_destroyed)

    def follow(self, window):
        """Passa a valer também para `window`, que pode ainda não estar na tela."""
        self.windows.append(window)
        self._listen(window)        # com um diálogo modal aberto, o GTK entrega a ele os eventos da película
        window.connect("map", lambda *_: self.hidden and self._cover(window))
        window.connect("unrealize", lambda *_: self._release(window))
        window.connect_after("unrealize", lambda *_: self.shields.pop(window, None))
        window.connect("destroy", lambda *_: window in self.windows and self.windows.remove(window))

    def hide(self):
        """Esconde no próximo ciclo do laço: o evento do controle não espera o GDK."""
        if self.hidden or self.hide_queued or not self.may_hide():
            return
        self.hide_queued = True
        GLib.idle_add(self._apply, True)

    def show(self):
        if self.hidden or self.hide_queued:
            self._apply(False)

    def _apply(self, hidden):
        if hidden and not self.hide_queued:
            return GLib.SOURCE_REMOVE       # o mouse voltou antes de o pedido ser atendido
        self.hide_queued = False
        if not self.may_change():
            return GLib.SOURCE_REMOVE
        self.hidden = hidden
        for window in list(self.windows):
            if not hidden:
                self._uncover(window)
            elif window.get_mapped():
                self._cover(window)
        return GLib.SOURCE_REMOVE

    def _on_screen_destroyed(self, *_args):
        """O monitor segue vivo depois do Launcher: nada fica para trás."""
        for window in list(self.shields):
            self._release(window)
        self.receiver.destroy()

    def _listen(self, widget):
        widget.connect("motion-notify-event", self._on_shield_motion)
        for signal in ("button-press-event", "scroll-event", "touch-event"):
            widget.connect(signal, self._on_shield_use)

    def _is_shield(self, event):
        return any(event.window == shield.window for shield in self.shields.values())

    def _on_shield_motion(self, widget, event):
        if self._is_shield(event) and self.on_motion is not None:
            self.on_motion(widget, event)
        return False

    def _on_shield_use(self, _widget, event):
        if not self._is_shield(event):
            return False
        if self.on_use is not None:
            self.on_use()
        self.show()
        return True

    def _cover(self, window):
        if window not in self.shields:
            self.shields[window] = Shield(window.get_window(), self.receiver)
        self.shields[window].show()

    def _uncover(self, window):
        if window in self.shields:
            self.shields[window].hide()

    def _release(self, window):
        if window in self.shields:
            self.shields[window].release()


class Shield:
    """Película sobre uma janela do GDK (`parent`). Nunca chame `destroy()` nela: o PyGObject soltaria a referência
    duas vezes. Ela é destruída junto com `parent`."""

    def __init__(self, parent, receiver):
        self.parent, self.receiver = parent, receiver
        self.clock, self.handler = parent.get_frame_clock(), None
        attributes = Gdk.WindowAttr()
        attributes.window_type = Gdk.WindowType.CHILD
        attributes.wclass = Gdk.WindowWindowClass.INPUT_ONLY
        attributes.x = attributes.y = 0
        attributes.width, attributes.height = parent.get_width(), parent.get_height()
        attributes.event_mask = SHIELD_EVENTS
        self.window = Gdk.Window.new(parent, attributes, Gdk.WindowAttributesType.X | Gdk.WindowAttributesType.Y)
        receiver.register_window(self.window)

    def show(self):
        if self.handler is not None:
            return
        blank = Gdk.Cursor.new_for_display(self.parent.get_display(), Gdk.CursorType.BLANK_CURSOR)
        self.parent.set_cursor(blank)
        self.window.set_cursor(blank)
        self._keep_on_top()
        self.window.show()
        self.handler = self.clock.connect("after-paint", self._keep_on_top)

    def hide(self):
        if self.handler is None:
            return
        self.clock.disconnect(self.handler)
        self.handler = None
        self.window.hide()
        self.parent.set_cursor(None)

    def release(self):
        self.hide()
        if self.receiver is not None:
            self.receiver.unregister_window(self.window)
            self.receiver = None

    def _keep_on_top(self, *_args):
        """Um item ou uma lista que acabou de aparecer nasce por cima da película."""
        size = self.parent.get_width(), self.parent.get_height()
        if (self.window.get_width(), self.window.get_height()) != size:
            self.window.resize(*size)
        if self.parent.get_children()[0] != self.window:
            self.window.raise_()
