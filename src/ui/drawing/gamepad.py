"""Desenho do controle, com a geometria lida do SVG e os botões em uso realçados."""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import cairo

import paths
from config.schema import DEFAULT_BUTTON_MAPPING
from input.buttons import BUTTON_NAMES
from ..common.button_labels import BUTTON_FUNCTIONS, friendly_button_label
from .shapes import BLUE, DARK, EDGE_OFF, EDGE_ON, INK_OFF, INK_ON, label, round_rect

# A geometria vem do SVG do usuário (resources/icons/controle_xbox.svg): o contorno do corpo
# (`corpo`) e as posições dos botões (pelos `id`), então editar o SVG não exige mexer no código.
CONTROLLER_SVG = paths.icons_dir() / "controle_xbox.svg"
# respiro em volta do SVG (esquerda, topo, direita, base): o topo leva gatilhos (LT/RT) e para-choques (LB/RB)
GAMEPAD_ART_PAD = (36.0, 62.0, 36.0, 40.0)
_SVG_FUNCTION_IDS = {
    "botao-verde": "confirm", "botao-vermelho": "back", "botao-azul": "close", "botao-amarelo": "edit",
    "botao-menu-esquerdo": "select", "botao-menu-direito": "start", "botao-central": "home",
}


def _parse_svg_path(data):
    """Comandos absolutos M/L/H/V/Q/Z do atributo `d` do SVG -> lista de tuplas (comando, *números)."""
    tokens = re.findall(r"[MLHVQZ]|-?\d+(?:\.\d+)?", str(data or ""))
    ops, index, arity = [], 0, {"M": 2, "L": 2, "H": 1, "V": 1, "Q": 4, "Z": 0}
    while index < len(tokens):
        command = tokens[index]
        if command not in arity:
            return []
        count = arity[command]
        try:
            numbers = [float(value) for value in tokens[index + 1:index + 1 + count]]
        except ValueError:
            return []
        if len(numbers) != count:
            return []
        ops.append((command, *numbers))
        index += 1 + count
    return ops


def load_controller_art(path=None):
    """Lê o SVG do controle: tamanho, contorno do corpo e posição (cx, cy, raio) de cada botão.

    Retorna None se o arquivo faltar/for inválido ou não tiver todos os botões (a instalação está incompleta).
    """
    path = Path(path or CONTROLLER_SVG)
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    try:
        view = [float(v) for v in str(root.get("viewBox", "")).replace(",", " ").split()]
        width, height = (view[2], view[3]) if len(view) == 4 else (float(root.get("width")), float(root.get("height")))
    except (TypeError, ValueError):
        return None
    circles, body = {}, []
    for element in root.iter():
        if element.tag.endswith("circle") and element.get("id"):
            try:
                circles[element.get("id")] = (float(element.get("cx")), float(element.get("cy")), float(element.get("r")))
            except (TypeError, ValueError):
                continue
        elif element.tag.endswith("path") and element.get("id") == "corpo":
            body = _parse_svg_path(element.get("d"))
    spots = {function: circles[identifier] for identifier, function in _SVG_FUNCTION_IDS.items() if identifier in circles}
    pad = circles.get("base-direcional")
    if len(spots) != len(_SVG_FUNCTION_IDS) or pad is None or not body or width <= 0 or height <= 0:
        return None
    cx, cy, radius = pad
    arm, spot = radius * 0.53, radius * 0.28
    spots.update({
        "dpad_up": (cx, cy - arm, spot), "dpad_down": (cx, cy + arm, spot),
        "dpad_left": (cx - arm, cy, spot), "dpad_right": (cx + arm, cy, spot),
    })
    sticks = {name: circles[identifier] for name, identifier in (("L3", "analogico-esquerdo"), ("R3", "analogico-direito"))
              if identifier in circles}
    return {"path": str(path), "width": width, "height": height, "spots": spots, "body": body,
            "dpad": pad, "sticks": sticks}


def gamepad_parts(art):
    """Botões físicos desenhados: {nome: {"shape": "circle"|"rect", "cx", "cy", "w", "h"}} no espaço do desenho."""
    ox, oy = GAMEPAD_ART_PAD[0], GAMEPAD_ART_PAD[1]
    spots = art["spots"]
    parts = {}

    def circle(name, x, y, r):
        parts[name] = {"shape": "circle", "cx": x + ox, "cy": y + oy, "w": 2 * r, "h": 2 * r}

    def rect(name, x, y, w, h):
        parts[name] = {"shape": "rect", "cx": x + ox, "cy": y + oy, "w": w, "h": h}

    for name, function in (("A", "confirm"), ("B", "back"), ("X", "close"), ("Y", "edit")):
        circle(name, *spots[function][:2], 23.8)
    circle("HOME", *spots["home"][:2], 27)
    rect("SELECT", *spots["select"][:2], 66, 30)
    rect("START", *spots["start"][:2], 66, 30)
    for name, (x, y, r) in art["sticks"].items():
        circle(name, x, y, r)
    px, py, pr = art["dpad"]
    reach = pr * 0.70
    for name, (dx, dy) in (("↑", (0, -reach)), ("↓", (0, reach)), ("←", (-reach, 0)), ("→", (reach, 0))):
        rect(name, px + dx, py + dy, 36, 36)
    width = art["width"]
    for name, x, y, w in (("LT", 172, -40, 112), ("RT", width - 172, -40, 112),
                          ("LB", 172, 2, 128), ("RB", width - 172, 2, 128)):
        rect(name, x, y, w, 28)
    return parts


CONTROLLER_ART = load_controller_art()
# função -> (cx, cy, raio) do botão físico PADRÃO dela (onde o anel aparece com o mapeamento original)
GAMEPAD_BUTTON_SPOTS = {}
GAMEPAD_PARTS = {}
GAMEPAD_DRAWING_W, GAMEPAD_DRAWING_H = 640.0, 380.0
if CONTROLLER_ART is not None:
    GAMEPAD_DRAWING_W = CONTROLLER_ART["width"] + GAMEPAD_ART_PAD[0] + GAMEPAD_ART_PAD[2]
    GAMEPAD_DRAWING_H = CONTROLLER_ART["height"] + GAMEPAD_ART_PAD[1] + GAMEPAD_ART_PAD[3]
    GAMEPAD_PARTS = gamepad_parts(CONTROLLER_ART)
    GAMEPAD_BUTTON_SPOTS = {
        function: (
            GAMEPAD_PARTS[BUTTON_NAMES[code]]["cx"], GAMEPAD_PARTS[BUTTON_NAMES[code]]["cy"],
            min(GAMEPAD_PARTS[BUTTON_NAMES[code]]["w"], GAMEPAD_PARTS[BUTTON_NAMES[code]]["h"]) / 2,
        )
        for function, code in DEFAULT_BUTTON_MAPPING.items()
    }


def _trace_svg_body(cr, ops, dx, dy):
    """Traça o contorno `corpo` do SVG (Q vira curva cúbica equivalente) deslocado por (dx, dy)."""
    cr.new_path()
    x = y = 0.0
    for command, *n in ops:
        if command == "M":
            x, y = n[0] + dx, n[1] + dy
            cr.move_to(x, y)
        elif command == "L":
            x, y = n[0] + dx, n[1] + dy
            cr.line_to(x, y)
        elif command == "H":
            x = n[0] + dx
            cr.line_to(x, y)
        elif command == "V":
            y = n[0] + dy
            cr.line_to(x, y)
        elif command == "Q":
            qx, qy, ex, ey = n[0] + dx, n[1] + dy, n[2] + dx, n[3] + dy
            cr.curve_to(x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y), ex + 2 / 3 * (qx - ex), ey + 2 / 3 * (qy - ey), ex, ey)
            x, y = ex, ey
        elif command == "Z":
            cr.close_path()


def _part_path(cr, part, grow=0.0):
    if part["shape"] == "circle":
        cr.new_path()
        cr.arc(part["cx"], part["cy"], part["w"] / 2 + grow, 0, 2 * math.pi)
    else:
        w, h = part["w"] + 2 * grow, part["h"] + 2 * grow
        round_rect(cr, part["cx"] - w / 2, part["cy"] - h / 2, w, h, min(11.0 + grow, h / 2))


def _pad_arrow(cr, name, part, rgb):
    cx, cy, a = part["cx"], part["cy"], 9.0
    cr.set_source_rgb(*rgb)
    cr.new_path()
    if name == "↑":
        cr.move_to(cx, cy - a); cr.line_to(cx + a, cy + a * 0.7); cr.line_to(cx - a, cy + a * 0.7)
    elif name == "↓":
        cr.move_to(cx, cy + a); cr.line_to(cx + a, cy - a * 0.7); cr.line_to(cx - a, cy - a * 0.7)
    elif name == "←":
        cr.move_to(cx - a, cy); cr.line_to(cx + a * 0.7, cy - a); cr.line_to(cx + a * 0.7, cy + a)
    else:
        cr.move_to(cx + a, cy); cr.line_to(cx - a * 0.7, cy - a); cr.line_to(cx - a * 0.7, cy + a)
    cr.close_path()
    cr.fill()


def gamepad_used_parts(mapping):
    """{nome do botão físico: função} dos botões em uso; funções cujo código não está no desenho vão a parte."""
    used, undrawn = {}, []
    for function, code in (mapping or {}).items():
        try:
            name = BUTTON_NAMES.get(int(code))
        except (TypeError, ValueError):
            name = None
        if name is not None and name in GAMEPAD_PARTS:
            used[name] = function
        else:
            undrawn.append((function, code))
    return used, undrawn


def draw_xbox_controller(cr, width, height, highlight=None, mapping=None):
    """Ícone do controle na tela Remapear, na mesma linguagem do teclado: corpo (contorno do SVG do usuário)
    com "teclas" para cada botão; as teclas em uso ficam azuis e o botão da função sendo remapeada ganha um anel.

    `mapping` = {função: código evdev} (padrão: o mapeamento de fábrica). Sem o SVG, não desenha nada.
    """
    art = CONTROLLER_ART
    if art is None:
        return
    mapping = DEFAULT_BUTTON_MAPPING if mapping is None else mapping
    width, height = max(1, width), max(1, height)
    scale = min(width / GAMEPAD_DRAWING_W, height / GAMEPAD_DRAWING_H)
    cr.save()
    cr.translate((width - GAMEPAD_DRAWING_W * scale) / 2.0, (height - GAMEPAD_DRAWING_H * scale) / 2.0)
    cr.scale(scale, scale)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    ox, oy = GAMEPAD_ART_PAD[0], GAMEPAD_ART_PAD[1]
    used, undrawn = gamepad_used_parts(mapping)

    def key(name, text=None, size=18):
        part = GAMEPAD_PARTS[name]
        active = name in used
        _part_path(cr, part)
        cr.set_source_rgb(*(BLUE if active else DARK))
        cr.fill_preserve()
        cr.set_source_rgb(*(EDGE_ON if active else EDGE_OFF))
        cr.set_line_width(2.2)
        cr.stroke()
        ink = INK_ON if active else INK_OFF
        if name in ("↑", "↓", "←", "→"):
            _pad_arrow(cr, name, part, ink)
        else:
            label(cr, text or name, part["cx"], part["cy"], size, ink, active)

    cr.save()                                                   # sombra, corpo e contorno
    cr.translate(0, 7)
    _trace_svg_body(cr, art["body"], ox, oy)
    cr.set_source_rgba(0, 0, 0, 0.35)
    cr.fill()
    cr.restore()
    _trace_svg_body(cr, art["body"], ox, oy)
    gradient = cairo.LinearGradient(0, oy, 0, oy + art["height"])
    gradient.add_color_stop_rgb(0, 0.30, 0.36, 0.45)
    gradient.add_color_stop_rgb(1, 0.18, 0.22, 0.29)
    cr.set_source(gradient)
    cr.fill_preserve()
    cr.set_source_rgb(*EDGE_ON)
    cr.set_line_width(3.5)
    cr.stroke()
    for name in ("LT", "RT", "LB", "RB"):                        # gatilhos e para-choques
        key(name, size=17)
    px, py, pr = art["dpad"]                                     # base do direcional
    cr.arc(px + ox, py + oy, pr, 0, 2 * math.pi)
    cr.set_source_rgba(0.06, 0.08, 0.11, 0.55)
    cr.fill()
    for name in ("L3", "R3"):
        key(name, size=20)
    for name in ("↑", "↓", "←", "→", "A", "B", "X", "Y"):
        key(name, size=22)
    key("HOME", size=15)
    key("SELECT", size=12)
    key("START", size=12)
    ring = BUTTON_NAMES.get(int((mapping or {}).get(highlight, -1))) if highlight in (mapping or {}) else None
    if ring in GAMEPAD_PARTS:
        part = GAMEPAD_PARTS[ring]
        _part_path(cr, part, 6)
        cr.set_source_rgba(0.38, 0.65, 0.98, 0.95)
        cr.set_line_width(4)
        cr.stroke()
        _part_path(cr, part, 11)
        cr.set_source_rgba(0.38, 0.65, 0.98, 0.35)
        cr.set_line_width(5)
        cr.stroke()
    chip_x = 24.0                                                # botões mapeados que o desenho não tem
    labels = dict(BUTTON_FUNCTIONS)
    for function, code in undrawn:
        text = f"{friendly_button_label(code)}: {labels.get(function, function)}"
        chip_w = 14 + 8.2 * len(text)
        round_rect(cr, chip_x, GAMEPAD_DRAWING_H - 34, chip_w, 26, 13)
        cr.set_source_rgb(*BLUE)
        cr.fill_preserve()
        if function == highlight:
            cr.set_source_rgba(0.38, 0.65, 0.98, 0.95)
            cr.set_line_width(4)
        else:
            cr.set_source_rgb(*EDGE_ON)
            cr.set_line_width(1.6)
        cr.stroke()
        label(cr, text, chip_x + chip_w / 2, GAMEPAD_DRAWING_H - 21, 13, INK_ON, False)
        chip_x += chip_w + 10
    cr.restore()
