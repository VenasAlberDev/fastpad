"""Uma janela que continua no meio da tela, e inteira nela, quando as telas mudam com ela aberta."""
from __future__ import annotations

import logging

from ui.common import timers
from ui.gtk import Gdk, GLib

LOG = logging.getLogger("fastpad.displays")

SETTLE_MS = 300             # o gerenciador de janelas também a muda de lugar: a última palavra é a nossa
RESIZE_MS = 80              # o GTK e o servidor X refazem o tamanho antes de a janela ir para o meio
CHECKS_MS = (250, 500, 1000)      # o tamanho pode acabar de mudar depois da primeira vez, mais ainda com a escala nova


def work_area():
    """A área útil da tela principal; None sem tela."""
    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    return monitor.get_workarea() if monitor is not None else None


class ScreenFollower:
    """Centraliza `window` a cada mudança das telas, até ela fechar. `fit(área)` antes: a chance de ajustar o tamanho;
    False, dela, deixa a janela onde está."""

    def __init__(self, window, fit=None):
        self._window, self._fit, self._source = window, fit, None
        self._screen = window.get_screen()
        self._handlers = [self._screen.connect(name, self._on_change) for name in ("monitors-changed", "size-changed")]
        window.connect("destroy", self._stop)

    def _size(self):
        """O que se vê: o `get_size` não conta a barra de título desenhada pelo GTK."""
        width, height = self._window.get_size()
        bar = self._window.get_titlebar()
        return width, height + (bar.get_allocated_height() if bar is not None else 0)

    def _on_change(self, *_args):
        timers.cancel(self._source)
        self._source = GLib.timeout_add(SETTLE_MS, self._settle)

    def _settle(self):
        self._source = None
        area = work_area()
        if area is not None:
            if self._fit is not None and self._fit(area) is False:
                return GLib.SOURCE_REMOVE
            timers.cancel(self._source)
            self._source = GLib.timeout_add(RESIZE_MS, self._to_middle, 0)
        return GLib.SOURCE_REMOVE

    def _to_middle(self, check):
        self._source = None
        area = work_area()
        if area is not None:
            self._place(area.x + area.width / 2, area.y + area.height / 2, area)
            if check < len(CHECKS_MS):
                self._source = GLib.timeout_add(CHECKS_MS[check], self._to_middle, check + 1)
        return GLib.SOURCE_REMOVE

    def _place(self, center_x, center_y, area):
        if self._window.get_window() is None:
            return
        width, height = self._size()
        x, y = (int(max(start, min(center - size / 2, start + room - size))) for center, size, start, room in (
            (center_x, width, area.x, area.width), (center_y, height, area.y, area.height)))
        before = self._window.get_position()
        if tuple(before) != (x, y):
            LOG.info("DISPLAYS window “%s” %sx%s from %s to %s; area %s,%s %sx%s; scale %s", self._window.get_title(), width,
                     height, tuple(before), (x, y), area.x, area.y, area.width, area.height, self._window.get_scale_factor())
            self._window.move(x, y)

    def _stop(self, *_args):
        self._source = timers.cancel(self._source)
        for handler in self._handlers:
            self._screen.disconnect(handler)
        self._handlers = []
