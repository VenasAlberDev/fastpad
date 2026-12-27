"""Quem é o vizinho de cada item numa tela, pela posição: as regras da navegação, sem GTK.

Regra única para controle e teclado: esquerda/direita andam entre itens lado a lado; cima/baixo vão para a
linha mais próxima naquele sentido. Nas pontas não dá a volta, a não ser em quem pede (`around`, no teclado da senha). Toda tela usa isto por `ui/common/focus_navigator.py`.
"""
from __future__ import annotations

from typing import NamedTuple

DIRECTIONS = ("up", "down", "left", "right")
TIE = 4        # px: diferença de distância que é só arredondamento do tamanho de cada item
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}


class Rect(NamedTuple):
    x: float
    y: float
    width: float
    height: float

    @property
    def center_x(self):
        return self.x + self.width / 2

    @property
    def center_y(self):
        return self.y + self.height / 2


class Area(NamedTuple):
    """Região que rola: ocupa `rect` na área de fora (`parent`); os itens de dentro usam o próprio conteúdo.

    Sem isso, um item fora da vista pareceria estar abaixo do rodapé.
    """
    rect: Rect
    parent: object = None
    scroll_x: float = 0
    scroll_y: float = 0


def same_row(a, b):
    """Lado a lado: dividem na vertical ao menos metade da altura do menor."""
    shared = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    return shared > 0 and shared * 2 >= min(a.height, b.height)


def _sideways(rects, here, step):
    found = [(abs(rect.center_x - here.center_x), abs(rect.center_y - here.center_y), order, key)
             for order, (key, rect) in enumerate(rects.items())
             if (rect.center_x - here.center_x) * step > 0 and same_row(rect, here)]
    return min(found)[-1] if found else None


def next_row(rects, here, direction):
    """Chaves da linha mais próxima acima ou abaixo de `here`, na ordem da tela."""
    step = -1 if direction == "up" else 1
    ahead = sorted(((rect.center_y - here.center_y) * step, order, key, rect)
                   for order, (key, rect) in enumerate(rects.items())
                   if (rect.center_y - here.center_y) * step > 0 and not same_row(rect, here))
    row, nearer = [], []
    for _distance, _order, key, rect in ahead:
        if all(same_row(rect, other) for other in nearer):      # nada fica entre `here` e ele
            row.append(key)
        nearer.append(rect)
    return sorted(row, key=lambda key: rects[key].x)


def _pick(rects, row, here, direction):
    """Da linha, o de centro mais próximo. Quem cobre a linha inteira (campo largo, tabela) entra pelo começo.

    Bem no meio de dois, descer vai ao da direita e subir ao da esquerda: em linhas deslocadas em meio item, como as de
    um teclado, cada um desce para o seu e subir volta a ele."""
    if not row:
        return None
    left = min(rects[key].x for key in row)
    right = max(rects[key].x + rects[key].width for key in row)
    if here.x <= left and here.x + here.width >= right:
        return row[0]
    away = {key: abs(rects[key].center_x - here.center_x) for key in row}
    nearest = [key for key in row if away[key] - min(away.values()) <= TIE]
    return nearest[-1 if direction == "down" else 0]


def neighbor(rects, current, direction):
    """Vizinho de `current` em `rects` ({chave: Rect}), ou None se não há nada naquele sentido."""
    here = rects.get(current)
    if here is None or direction not in DIRECTIONS:
        return None
    others = {key: rect for key, rect in rects.items() if key != current}
    if direction in ("left", "right"):
        return _sideways(others, here, -1 if direction == "left" else 1)
    return _pick(others, next_row(others, here, direction), here, direction)


def around(rects, current, direction):
    """Como `neighbor` para os lados, mas sem sair da linha: depois da última tecla vem a primeira."""
    here = rects[current]
    row = {key: rect for key, rect in rects.items() if same_row(rect, here)}
    return neighbor(row, current, direction) or (min if direction == "right" else max)(row, key=lambda key: row[key].x)


class Trail:
    """Os movimentos para cima e para baixo de uma tela: voltar refaz o caminho, mesmo que o vizinho calculado seja outro.

    `items`, como em `find`: {chave: (região ou None, Rect)}.
    """

    def __init__(self):
        self.steps = []         # (de, direção, para)

    def back(self, here, direction, items):
        """De onde se veio, se o movimento desfaz o último; senão None."""
        if direction not in ("up", "down"):
            self.steps = []
            return None
        if not self.steps or self.steps[-1][2] != here:
            self.steps = []     # o foco mudou por fora (mouse, outra janela)
            return None
        origin, came, _here = self.steps[-1]
        if OPPOSITE[direction] != came or origin not in items:
            return None
        (area, there), (here_area, place) = items[origin], items[here]
        if area == here_area and (there.center_y < place.center_y) != (direction == "up"):
            self.steps = []     # a linha mudou de lugar (tabela de categorias): voltar iria para o outro lado
            return None
        self.steps.pop()
        return origin

    def went(self, here, direction, target):
        if direction in ("up", "down"):
            self.steps.append((here, direction, target))


def _enter(members, areas, area, here, direction):
    """O item por onde se entra numa região vindo de `here` (retângulo na área de fora)."""
    while area in areas:
        place, inside = areas[area], members[area]
        here = Rect(here.x - place.rect.x + place.scroll_x, here.y - place.rect.y + place.scroll_y,
                    here.width, here.height)
        if direction in ("up", "down"):
            edge = (min(rect.y for rect in inside.values()) - 2 if direction == "down"
                    else max(rect.y + rect.height for rect in inside.values()) + 1)
            here = here._replace(y=edge, height=1)
            area = _pick(inside, next_row(inside, here, direction), here, direction)
        else:
            area = (_sideways(inside, here, -1 if direction == "left" else 1)
                    or min(inside, key=lambda key: abs(inside[key].center_y - here.center_y)))
    return area


def find(items, areas, current, direction):
    """Vizinho de `current` numa tela com regiões que rolam.

    `items`: {chave: (região ou None, Rect)}; `areas`: {região: Area}. Anda dentro da região enquanto houver
    para onde ir; só então sai dela.
    """
    members = {}
    for key, (area, rect) in items.items():
        members.setdefault(area, {})[key] = rect
        while area is not None and area not in members.get(areas[area].parent, {}):
            parent = areas[area].parent
            members.setdefault(parent, {})[area] = areas[area].rect
            area = parent
    key, area = current, items[current][0]
    while True:
        target = neighbor(members[area], key, direction)
        if target is not None:
            return _enter(members, areas, target, members[area][key], direction)
        if area is None:
            return None
        key, area = area, areas[area].parent


def first(items, areas):
    """Por onde começar quando nada tem o foco: o item mais alto e, na mesma linha, o mais à esquerda."""
    if not items:
        return None
    outside = [rect for area, rect in items.values() if area is None]
    outside += [area.rect for area in areas.values() if area.parent is None]
    corner = Rect(min(rect.x for rect in outside), min(rect.y for rect in outside) - 2, 0, 1)
    return find({**items, corner: (None, corner)}, areas, corner, "down")
