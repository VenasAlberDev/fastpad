"""Controle deslizante: uma barra com uma bolinha, para escolher uma porcentagem."""
from __future__ import annotations

from ..gtk import Gdk, GObject, Gtk
from .component import Component


class Slider(Component, Gtk.Scale):
    """Porcentagem entre `low` e `high`, escrita à direita da barra; `mark` ganha um traço (o valor normal).

    Com o foco nele, esquerda e direita mudam o valor (`adjust`), de `stride` em `stride`; com o mouse, de `SNAP` em
    `SNAP`. Um valor de fora desses passos vale enquanto ninguém mexer.
    """
    STYLE = "slider-option"
    SNAP = 5
    MARK_SIZE = (2, 13)
    KNOB_RADIUS = 9             # o da folha de estilo: perto da bolinha, o traço não aparece

    def __init__(self, value, low, high, stride=25, mark=None, size=None, tooltip=None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.stride, self.mark = stride, mark
        self.set_adjustment(Gtk.Adjustment(value=value, lower=low, upper=high, step_increment=self.SNAP,
                                           page_increment=stride))
        self.set_digits(0)
        self.set_has_origin(True)                   # o trecho até a bolinha fica preenchido
        self.set_value_pos(Gtk.PositionType.RIGHT)
        if mark is not None:
            self.connect_after("draw", self._draw_mark)     # o `add_mark` do GTK não aparece com a nossa folha
        self.connect("format-value", lambda _scale, shown: f"{round(shown)}%")
        self.connect("change-value", self._on_mouse_value)
        self.connect("scroll-event", self._leave_wheel_to_page)
        self.dress(size=size, tooltip=tooltip)

    @property
    def percent(self) -> int:
        return round(self.get_value())

    def confirm(self):
        """Nada a confirmar: o valor já vale ao mudar."""

    def adjust(self, direction):
        if direction not in ("left", "right"):
            return False
        steps, rest = divmod(self.percent, self.stride)
        if direction == "right":
            steps += 1
        elif not rest:
            steps -= 1
        self.set_value(steps * self.stride)
        return True

    def _draw_mark(self, _scale, cr):
        bar, limits = self.get_range_rect(), self.get_adjustment()
        span = limits.get_upper() - limits.get_lower()
        if abs(self.mark - self.get_value()) / span * bar.width < self.KNOB_RADIUS + 2:
            return False
        width, height = self.MARK_SIZE
        x = bar.x + (self.mark - limits.get_lower()) / span * bar.width
        Gdk.cairo_set_source_rgba(cr, self.get_style_context().get_color(self.get_state_flags()))
        cr.rectangle(round(x - width / 2), bar.y + (bar.height - height) // 2, width, height)
        cr.fill()
        return False

    def _on_mouse_value(self, _scale, _scroll, value):
        self.set_value(round(value / self.SNAP) * self.SNAP)
        return True

    def _leave_wheel_to_page(self, *_args):
        """A roda rola a página, como sobre os outros itens, em vez de mudar o valor sem querer."""
        GObject.signal_stop_emission_by_name(self, "scroll-event")
        return False
