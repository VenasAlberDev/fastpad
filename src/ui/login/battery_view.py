"""A bateria do computador: um ícone preenchido até onde ela está, com a porcentagem dentro."""
from __future__ import annotations

import math

from ..gtk import Gtk, PangoCairo

WIDTH, HEIGHT, TIP = 78, 38, 5                      # medidas do desenho, em 1920x1080
LOW = 20
FULL_COLOR, LOW_COLOR = (0x2B / 255, 0x9A / 255, 0x49 / 255), (0xD0 / 255, 0x3E / 255, 0x46 / 255)
BOLT = ((6, 0), (0, 9), (4.5, 9), (3, 16), (10, 6), (5.5, 6))


def rounded(context, x, y, width, height, radius):
    radius = min(radius, width / 2, height / 2)
    for turn, (across, down) in enumerate(((width - radius, radius), (width - radius, height - radius),
                                           (radius, height - radius), (radius, radius))):
        context.arc(x + across, y + down, radius, (turn - 1) * math.pi / 2, turn * math.pi / 2)
    context.close_path()


class BatteryView(Gtk.DrawingArea):
    """`battery`: `machine_status.Battery`."""

    def __init__(self, scale, battery):
        super().__init__(valign=Gtk.Align.CENTER)
        self.scale, self.battery = scale, battery
        self.set_size_request(scale(WIDTH + TIP), scale(HEIGHT))
        self.get_style_context().add_class("battery")
        self.get_accessible().set_name(f"{battery.level}%")
        self.connect("draw", self._draw)

    @property
    def low(self) -> bool:
        return self.battery.level <= LOW and not self.battery.charging

    def _draw(self, _view, context):
        context.scale(self.scale.factor, self.scale.factor)
        inside = WIDTH - 10
        rounded(context, 5, 5, inside, HEIGHT - 10, 5)
        context.set_source_rgba(0, 0, 0, 0.35)
        context.fill_preserve()
        context.save()
        context.clip()
        context.rectangle(5, 5, inside * min(100, self.battery.level) / 100, HEIGHT - 10)
        context.set_source_rgb(*(LOW_COLOR if self.low else FULL_COLOR))
        context.fill()
        context.restore()
        color = self.get_style_context().get_color(self.get_state_flags())
        context.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        context.set_line_width(2.5)
        rounded(context, 1.25, 1.25, WIDTH - 2.5, HEIGHT - 2.5, 9)
        context.stroke()
        rounded(context, WIDTH + 1, HEIGHT / 2 - 7, TIP - 1, 14, 2)
        context.fill()
        context.scale(1 / self.scale.factor, 1 / self.scale.factor)
        layout, size = self.create_pango_layout(f"{self.battery.level}%"), self.scale.factor
        wide, tall = layout.get_pixel_size()
        bolt = 13 * size if self.battery.charging else 0
        left = (WIDTH * size - wide - bolt) / 2
        if bolt:
            context.move_to(left + BOLT[0][0] * size, (HEIGHT / 2 - 8 + BOLT[0][1]) * size)
            for x, y in BOLT[1:]:
                context.line_to(left + x * size, (HEIGHT / 2 - 8 + y) * size)
            context.close_path()
            context.fill()
        context.move_to(left + bolt, (HEIGHT * size - tall) / 2)
        PangoCairo.show_layout(context, layout)
        return False
