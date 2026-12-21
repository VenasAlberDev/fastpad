"""Formas, texto e cores comuns aos desenhos do controle e do teclado."""
from __future__ import annotations

import math

import cairo

BLUE, DARK = (0.15, 0.39, 0.92), (0.10, 0.13, 0.17)                     # tecla em uso e tecla livre
EDGE_ON, EDGE_OFF = (0.62, 0.70, 0.81), (0.38, 0.45, 0.55)
INK_ON, INK_OFF = (1, 1, 1), (0.62, 0.69, 0.79)


def round_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def label(cr, text, cx, cy, size, rgb, bold=True):
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)
    x_bearing, y_bearing, width, height, _xa, _ya = cr.text_extents(text)
    cr.set_source_rgb(*rgb)
    cr.move_to(cx - width / 2 - x_bearing, cy - height / 2 - y_bearing)
    cr.show_text(text)
    cr.new_path()
