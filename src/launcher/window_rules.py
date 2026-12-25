"""Regras puras da tela "Janelas": ordem da lista, posições prontas e ajuste do tamanho. Retângulos são (x, y, largura, altura)."""
from __future__ import annotations

MODES = ("windows", "window-actions", "window-adjust")          # as telas do Launcher que tratam de janelas
# Posição -> (x, y, largura, altura), em partes da área útil do monitor. Na ordem da grade, três por linha.
PLACES = {
    "top-left": (0, 0, 1 / 2, 1 / 2), "top": (0, 0, 1, 1 / 2), "top-right": (1 / 2, 0, 1 / 2, 1 / 2),
    "left": (0, 0, 1 / 2, 1), "center": (1 / 6, 1 / 6, 2 / 3, 2 / 3), "right": (1 / 2, 0, 1 / 2, 1),
    "bottom-left": (0, 1 / 2, 1 / 2, 1 / 2), "bottom": (0, 1 / 2, 1, 1 / 2), "bottom-right": (1 / 2, 1 / 2, 1 / 2, 1 / 2),
}
SMALLEST = (240, 160)


def keep_order(shown, current):
    """`current` na ordem em que já está na tela: uma lista que se reordena sozinha troca o item sob o dedo. Novas, no começo."""
    places = {window.xid: index for index, window in enumerate(shown)}
    return sorted(current, key=lambda window: places.get(window.xid, -1))


def placed(place, area):
    """O retângulo da posição pronta dentro da área útil. As metades se encostam sem sobra nem falta de pixel."""
    x, y, width, height = area
    left, top, part_width, part_height = PLACES[place]
    start_x, start_y = round(x + left * width), round(y + top * height)
    return (start_x, start_y, round(x + (left + part_width) * width) - start_x,
            round(y + (top + part_height) * height) - start_y)


def area_of(frame, areas):
    """A área útil do monitor em que está a maior parte da janela."""
    def shared(area):
        width = min(frame[0] + frame[2], area[0] + area[2]) - max(frame[0], area[0])
        height = min(frame[1] + frame[3], area[1] + area[3]) - max(frame[1], area[1])
        return max(0, width) * max(0, height)
    return max(areas, key=shared)


def adjusted(frame, move, grow, areas, smallest=(0, 0)):
    """`frame` andando `move` e crescendo `grow` pixels, sem sumir da tela nem ficar pequena demais.

    `smallest`: o mínimo que o programa aceita. Abaixo dele a janela para, mas o pedido continuaria encolhendo, e a volta
    só apareceria depois de desfeito esse excesso. O mesmo vale para as bordas, onde o gerenciador segura a janela: ela só
    fica para fora o quanto já estava. Nenhum limite muda o tamanho de quem já passava dele: mover não redimensiona."""
    left, top = min(area[0] for area in areas), min(area[1] for area in areas)
    right, bottom = max(area[0] + area[2] for area in areas), max(area[1] + area[3] for area in areas)
    width, height = (
        min(max(size + more, min(size, max(least, program))), max(size, whole))
        for size, more, least, program, whole in zip(frame[2:], grow, SMALLEST, smallest, (right - left, bottom - top)))
    furthest_x = max(right, frame[0] + frame[2]) - width
    furthest_y = max(bottom, frame[1] + frame[3]) - height
    x = max(min(frame[0] + move[0], furthest_x), min(left, frame[0]))
    y = max(min(frame[1] + move[1], furthest_y), top)                       # a barra de título fica alcançável
    return x, y, width, height


def actions_for(window, current_desktop):
    """O que a tela de ações oferece: (ações, posições). Vazio se a janela não aceita ou não dá para fazer daqui."""
    here = window.desktop in (None, current_desktop)
    if window.minimized and not here:
        return (), ()                           # tirá-la de minimizada levaria a pessoa para lá, sem o Launcher
    actions = []
    if window.can_maximize:
        actions.append("restore" if window.maximized else "maximize")
    if window.can_fullscreen:
        actions.append("leave-fullscreen" if window.fullscreen else "fullscreen")
    if window.can_minimize and not window.minimized:
        actions.append("minimize")
    if window.can_resize and here and not window.minimized:
        actions.append("adjust")                # precisa estar à vista
    return tuple(actions), tuple(PLACES) if window.can_resize else ()
