"""Botão do canto do Launcher (engrenagem e Bluetooth): o contorno é um só, qualquer que seja o símbolo."""
from __future__ import annotations

from ui.components.button import Button
from ui.gtk import Gtk, PangoCairo

SIZE = (44, 38)


class CornerButton(Button):
    """`paint(area, cr)` desenha o símbolo, na cor do texto e com o centro em (0, 0).

    O símbolo é desenhado, e não um item com tamanho próprio, para não esticar o botão.
    """

    def __init__(self, on_click, paint, style, tooltip=None):
        super().__init__(on_click=on_click, style=style, size=SIZE, tooltip=tooltip, focusable=False)
        self.get_style_context().add_class("corner-button")
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.glyph = Gtk.DrawingArea()
        self.glyph.connect("draw", self._draw, paint)
        self.add(self.glyph)

    @staticmethod
    def _draw(area, cr, paint):
        context = area.get_style_context()
        color = context.get_color(context.get_state())
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.translate(area.get_allocated_width() / 2, area.get_allocated_height() / 2)
        paint(area, cr)
        return False


def paint_gear(area, cr):
    layout = area.create_pango_layout("⚙")
    ink, _logical = layout.get_pixel_extents()
    cr.move_to(-ink.x - ink.width / 2, -ink.y - ink.height / 2)
    PangoCairo.show_layout(cr, layout)
