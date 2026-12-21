"""Desenho do teclado: corpo arredondado, fileiras de teclas e cabo; as teclas em uso ficam realçadas."""
from __future__ import annotations

import cairo

from i18n import _
from input import keyboard as keyboard_mapping
from .shapes import BLUE, DARK, EDGE_OFF, EDGE_ON, INK_OFF, INK_ON, label, round_rect

KEYBOARD_DRAWING_W, KEYBOARD_DRAWING_H = 700.0, 360.0
_KB_UNIT, _KB_KEY, _KB_X0, _KB_Y0 = 42.0, 35.0, 36.0, 146.0
_KB_ROWS = (
    (0.0, [("Escape", "ESC", 1)] + [(c, c.upper(), 1) for c in "qwertyuiop"]),
    (0.5, [(c, c.upper(), 1) for c in "asdfghjkl"] + [("Return", "ENTER", 1.5)]),
    (0.0, [("Shift_L", "SHIFT", 2)] + [(c, c.upper(), 1) for c in "zxcvbnm"] + [("Shift_R", "SHIFT", 2)]),
    (0.0, [("Control_L", "CTRL", 1.5), ("Alt_L", "ALT", 1.5), ("space", _("SPACE"), 5),
           ("Alt_R", "ALT", 1.5), ("Control_R", "CTRL", 1.5)]),
)
_KB_ARROWS = {"Up": (13.0, 2), "Left": (12.0, 3), "Down": (13.0, 3), "Right": (14.0, 3)}


def keyboard_layout_rects():
    """{nome GDK da tecla: ((x, y, largura, altura), rótulo)} no espaço de desenho do teclado."""
    def rect(row, column, units):
        return (_KB_X0 + column * _KB_UNIT, _KB_Y0 + row * _KB_UNIT, units * _KB_UNIT - (_KB_UNIT - _KB_KEY), _KB_KEY)
    rects = {}
    for row, (offset, keys) in enumerate(_KB_ROWS):
        column = offset
        for name, label, units in keys:
            rects[name] = (rect(row, column, units), label)
            column += units
    for name, (column, row) in _KB_ARROWS.items():
        rects[name] = (rect(row, column, 1), name)
    return rects


def keyboard_extra_keys(mapping, global_label=None):
    """Teclas mapeadas que não existem no desenho (ex.: F2, NITRO): [(rótulo, ação)]."""
    drawn = set(keyboard_layout_rects())
    extras = []
    for action, name in mapping.items():
        key = keyboard_mapping.canonical(name)
        if action == keyboard_mapping.GLOBAL_ACTION:
            if key in drawn:
                continue
            label = global_label or (keyboard_mapping.key_label(key) if key else "")
            if label:
                extras.append((label, action))
        elif key not in drawn:
            extras.append((keyboard_mapping.key_label(key), action))
    return extras


def _kb_arrow(cr, name, x, y, w, h, rgb):
    cx, cy, a = x + w / 2, y + h / 2, 7
    cr.set_source_rgb(*rgb)
    cr.new_path()
    if name == "Up":
        cr.move_to(cx, cy - a); cr.line_to(cx + a, cy + a * 0.7); cr.line_to(cx - a, cy + a * 0.7)
    elif name == "Down":
        cr.move_to(cx, cy + a); cr.line_to(cx + a, cy - a * 0.7); cr.line_to(cx - a, cy - a * 0.7)
    elif name == "Left":
        cr.move_to(cx - a, cy); cr.line_to(cx + a * 0.7, cy - a); cr.line_to(cx + a * 0.7, cy + a)
    else:
        cr.move_to(cx + a, cy); cr.line_to(cx - a * 0.7, cy - a); cr.line_to(cx - a * 0.7, cy + a)
    cr.close_path()
    cr.fill()


def draw_keyboard(cr, width, height, mapping, highlight=None, global_label=None):
    width, height = max(1, width), max(1, height)
    scale = min(width / KEYBOARD_DRAWING_W, height / KEYBOARD_DRAWING_H)
    cr.save()
    cr.translate((width - KEYBOARD_DRAWING_W * scale) / 2.0, (height - KEYBOARD_DRAWING_H * scale) / 2.0)
    cr.scale(scale, scale)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    path = ((330, 128), (330, 96, 300, 98, 250, 98), (150, 98, 70, 98, 70, 66), (70, 36, 120, 40, 160, 40))
    for rgb, line in (((0.11, 0.13, 0.17), 12), ((0.50, 0.58, 0.70), 7)):      # cabo
        cr.new_path()
        cr.move_to(*path[0])
        for curve in path[1:]:
            cr.curve_to(*curve)
        cr.line_to(520, 40)
        cr.set_source_rgb(*rgb)
        cr.set_line_width(line)
        cr.stroke()
    round_rect(cr, 12, 124, KEYBOARD_DRAWING_W - 24, 190, 26)                 # corpo
    cr.set_source_rgba(0, 0, 0, 0.35)
    cr.save()
    cr.translate(0, 6)
    cr.fill()
    cr.restore()
    round_rect(cr, 12, 124, KEYBOARD_DRAWING_W - 24, 190, 26)
    gradient = cairo.LinearGradient(0, 124, 0, 314)
    gradient.add_color_stop_rgb(0, 0.30, 0.36, 0.45)
    gradient.add_color_stop_rgb(1, 0.18, 0.22, 0.29)
    cr.set_source(gradient)
    cr.fill_preserve()
    cr.set_source_rgb(*EDGE_ON)
    cr.set_line_width(3)
    cr.stroke()
    by_key = {keyboard_mapping.canonical(name): action for action, name in (mapping or {}).items() if name}
    for name, ((x, y, key_w, key_h), key_text) in keyboard_layout_rects().items():
        action = by_key.get(name)
        round_rect(cr, x, y, key_w, key_h, 7)
        cr.set_source_rgb(*(BLUE if action else DARK))
        cr.fill_preserve()
        cr.set_source_rgb(*(EDGE_ON if action else EDGE_OFF))
        cr.set_line_width(1.6)
        cr.stroke()
        ink = INK_ON if action else INK_OFF
        if name in _KB_ARROWS:
            _kb_arrow(cr, name, x, y, key_w, key_h, ink)
        else:
            label(cr, key_text, x + key_w / 2, y + key_h / 2, 12 if len(key_text) > 2 else 15, ink, bool(action))
        if action and action == highlight:
            round_rect(cr, x - 5, y - 5, key_w + 10, key_h + 10, 11)
            cr.set_source_rgba(0.38, 0.65, 0.98, 0.95)
            cr.set_line_width(4)
            cr.stroke()
    chip_x = 24.0                                                                  # teclas fora do desenho
    for key_text, action in keyboard_extra_keys(mapping or {}, global_label):
        text = f"{key_text}: {keyboard_mapping.action_label(action)}"
        chip_w = 14 + 8.2 * len(text)
        round_rect(cr, chip_x, 326, chip_w, 26, 13)
        cr.set_source_rgb(*BLUE)
        cr.fill_preserve()
        if action == highlight:
            cr.set_source_rgba(0.38, 0.65, 0.98, 0.95)
            cr.set_line_width(4)
        else:
            cr.set_source_rgb(*EDGE_ON)
            cr.set_line_width(1.6)
        cr.stroke()
        label(cr, text, chip_x + chip_w / 2, 339, 13, INK_ON, False)
        chip_x += chip_w + 10
    cr.restore()
