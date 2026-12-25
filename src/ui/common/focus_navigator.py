"""Navegação por posição de qualquer janela: acha os itens sozinho e leva o foco ao vizinho.

Tela nova não declara nada: basta usar os widgets comuns do GTK. As regras estão em `input/spatial.py`; aqui
ficam os itens da janela, as tabelas (andam por dentro antes de sair) e a volta pelo caminho de ida.

Tabelas com `row_actions` (os itens que agem sobre a linha escolhida): esquerda/direita numa linha levam a eles
(`row_entry`, ou o primeiro), sem mudar a linha, e voltar deles à tabela cai na linha escolhida, não na ponta. É a
exceção à disposição visual: os botões ficam abaixo, mas descer anda pelas linhas.

Exceção, quando o desenho da tela pede: `navigation_links` na janela, {(item, direção): destino}, no lugar do
vizinho calculado. Não há como tirar um item da navegação: tudo o que o mouse alcança, o controle alcança.
"""
from __future__ import annotations

from input import spatial
from ui.gtk import Gtk

ITEM_TYPES = (Gtk.Button, Gtk.Entry, Gtk.TreeView, Gtk.ComboBox, Gtk.Range, Gtk.Switch)


def _rect(widget, content):
    place = widget.translate_coordinates(content, 0, 0)
    return place and spatial.Rect(*place, widget.get_allocated_width(), widget.get_allocated_height())


def read_layout(window):
    """(itens, regiões que rolam) da janela, como `spatial.find` espera. A barra de título fica fora."""
    items, areas = {}, {}

    def walk(widget, content, area):
        if not widget.get_mapped():
            return
        if isinstance(widget, ITEM_TYPES):
            if widget.is_sensitive() and widget.get_can_focus():
                rect = _rect(widget, content)
                if rect is not None:
                    items[widget] = (area, rect)
            return
        if isinstance(widget, Gtk.ScrolledWindow):
            child = widget.get_child()
            inside = child.get_child() if isinstance(child, Gtk.Viewport) else child
            rect = _rect(widget, content)
            if inside is not None and rect is not None:
                areas[widget] = spatial.Area(
                    rect, area, widget.get_hadjustment().get_value(), widget.get_vadjustment().get_value())
                walk(inside, inside, widget)
            return
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                walk(child, content, area)

    root = window.get_child()
    if root is not None:
        walk(root, root, None)
    return items, areas


def table_row(table):
    """Linha em uso na tabela (a marcada; sem ela, a do cursor), ou None."""
    _model, row = table.get_selection().get_selected()
    path = table.get_model().get_path(row) if row is not None else table.get_cursor()[0]
    return path.get_indices()[0] if path is not None else None


class FocusNavigator:
    """`focus(item, linha)` põe o foco no item; `linha` só vale para tabelas."""

    def __init__(self, focus):
        self.focus = focus
        self.trail = []         # (de, direção, para) dos movimentos para cima/baixo: voltar refaz o caminho

    @staticmethod
    def current(window, items):
        """O item com o foco (o GTK pode dar o foco a um filho interno dele)."""
        widget = window.get_focus()
        while widget is not None and widget not in items:
            widget = widget.get_parent()
        return widget

    @staticmethod
    def neighbor(window, item, direction, layout=None):
        """O vizinho de `item`, sem mover o foco; None se não há nada naquele sentido."""
        items, areas = layout or read_layout(window)
        target = getattr(window, "navigation_links", {}).get((item, direction))
        return target if target in items else spatial.find(items, areas, item, direction)

    def move(self, window, direction):
        """Anda um passo. Sem vizinho, o foco fica onde está."""
        layout = read_layout(window)
        here = self.current(window, layout[0])
        if here is None:
            target = spatial.first(*layout)
            if target is not None:
                self.focus(target, 0)
            return
        vertical = direction in ("up", "down")
        if vertical and isinstance(here, Gtk.TreeView) and self._move_in_table(here, direction):
            return
        if not vertical:
            self.trail = []
            entry = self._row_entry(here, layout[0])
            if entry is not None:
                self.focus(entry, 0)
                return
        target = self._way_back(here, direction, layout[0])
        if target is None:
            target = self.neighbor(window, here, direction, layout)
            if target is None:
                return
            if vertical:
                self.trail.append((here, direction, target))
        self.focus(target, self._row_on_arrival(target, here, direction))

    def tab(self, window, forward=True):
        """Tab (Shift+Tab com `forward=False`): à direita (esquerda) e, no fim da linha, para baixo (cima).

        Só à direita, numa linha de um item só (Idioma, Comportamento) o Tab não andava.
        """
        before = window.get_focus()
        self.move(window, "right" if forward else "left")
        if window.get_focus() is before:
            self.move(window, "down" if forward else "up")

    @staticmethod
    def _row_entry(table, items):
        """O item de `row_actions` a que esquerda/direita levam a partir de uma linha da tabela; senão None."""
        if not isinstance(table, Gtk.TreeView) or table_row(table) is None:
            return None
        actions = getattr(table, "row_actions", ())
        entry = getattr(table, "row_entry", None) or (actions[0] if actions else None)
        return entry if entry in items else None

    @staticmethod
    def _row_on_arrival(target, here, direction):
        """Linha ao entrar numa tabela: a escolhida, vindo dos itens que agem sobre ela; senão a ponta mais próxima."""
        if not isinstance(target, Gtk.TreeView):
            return 0
        if here in getattr(target, "row_actions", ()):
            row = table_row(target)
            if row is not None:
                return row
        return max(0, len(target.get_model()) - 1) if direction == "up" else 0

    def _move_in_table(self, table, direction):
        rows, row, step = len(table.get_model()), table_row(table), -1 if direction == "up" else 1
        if row is None:
            row = 0 if step > 0 else rows - 1
        if not 0 <= row + step < rows:
            return False
        self.focus(table, row + step)
        return True

    def _way_back(self, here, direction, items):
        """De onde se veio, se o movimento desfaz o último; senão None."""
        if not self.trail or self.trail[-1][2] is not here:
            self.trail = []         # o foco mudou por fora (mouse, outra janela)
            return None
        origin, came, _here = self.trail[-1]
        if spatial.OPPOSITE[direction] != came or origin not in items:
            return None
        (area, there), (here_area, place) = items[origin], items[here]
        if area == here_area and (there.center_y < place.center_y) != (direction == "up"):
            self.trail = []         # a linha mudou de lugar (tabela de categorias): voltar iria para o outro lado
            return None
        self.trail.pop()
        return origin
