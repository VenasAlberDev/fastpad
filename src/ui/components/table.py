"""Tabela: linhas que se escolhem e se confirmam."""
from __future__ import annotations

from typing import NamedTuple

from system.sounds import PLAYER

from ..gtk import GLib, Gtk, Pango
from .component import Component, contains, on_focus_moved


class Column(NamedTuple):
    """Uma coluna: `index` é a coluna do modelo que ela mostra."""
    title: str
    index: int
    width: int | None = None            # None: ocupa o que sobrar da largura
    check: bool = False                 # caixa de marcar, em vez de texto
    visible_index: int | None = None    # coluna do modelo que diz em quais linhas a caixa aparece


class Table(Component, Gtk.TreeView):
    """A tabela e a sua área de rolagem (`scroller`, que é o que vai na tela).

    `on_confirm(linha)` atende o botão A, o Enter, o clique duplo e o clique na caixa de marcar.
    A linha escolhida só continua valendo fora da tabela enquanto o foco está em `row_actions`: os itens que agem sobre ela.
    Esquerda/direita numa linha levam a `row_entry` (sem ele, ao primeiro de `row_actions`), mantendo a linha; de lá,
    voltar à tabela cai na mesma linha. `on_remove` e `on_edit`, se houver, atendem os atalhos de remover (X, Delete) e
    de editar (Y) com o foco na tabela. `hint` é a legenda desses atalhos: vai logo abaixo de `scroller` e só tem texto
    com o foco na tabela (vazia, guarda a altura: nada abaixo se mexe).
    A altura acompanha o conteúdo entre `min_height` e `max_height` (pixels) ou até `max_rows` linhas (`fit_height`).
    """
    BOTTOM_PAD = 12                     # folga depois da última linha, quando o limite é em pixels
    EXPANDING_MIN_WIDTH = 110

    def __init__(self, model, columns, on_confirm, row_padding=12, search=True,
                 min_height=None, max_height=None, max_rows=None):
        super().__init__(model=model)
        self.dress()
        self.row_actions = ()
        self.row_entry = None
        self.on_remove = None
        self.on_edit = None
        self.can_remove = None              # (linha) -> bool: o atalho de remover vale para ela; None: sempre
        self.min_height, self.max_height, self.max_rows = min_height, max_height, max_rows
        self.on_confirm = on_confirm
        self.set_headers_visible(True)
        self.set_enable_search(search)
        for column in columns:
            self.append_column(self._check_column(column) if column.check else self._text_column(column, row_padding))
        self._check_index = next((column.index for column in columns if column.check), None)
        self.connect("row-activated", lambda _table, path, _column: self._confirm_row(path.get_indices()[0]))
        self.connect("focus-out-event", self._on_focus_out)
        on_focus_moved(self, self._mark_row_in_use)

        self.hint = Gtk.Label(xalign=0)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)     # nunca rolagem lateral
        # O Viewport da página usa a altura MÍNIMA dos filhos: é o mínimo que cresce com a lista.
        if min_height is not None:
            self.scroller.set_min_content_height(min_height)
        if max_height is not None:
            self.scroller.set_max_content_height(max_height)
        self.scroller.add(self)
        if max_rows is not None:
            self.scroller.connect("map", lambda *_: GLib.idle_add(self.fit_height))

    def _check_column(self, column):
        renderer = Gtk.CellRendererToggle()
        renderer.connect("toggled", lambda _renderer, path: self._confirm_row(int(path)))
        links = {"active": column.index}
        if column.visible_index is not None:
            links["visible"] = column.visible_index
        view = Gtk.TreeViewColumn(column.title, renderer, **links)
        view.set_fixed_width(column.width)
        return view

    def _text_column(self, column, row_padding):
        """Largura fixa, nome expansível; a elipse evita rolagem lateral."""
        renderer = Gtk.CellRendererText(xpad=6, ypad=row_padding, ellipsize=Pango.EllipsizeMode.END)
        view = Gtk.TreeViewColumn(column.title, renderer, text=column.index)
        view.set_expand(column.width is None)
        # FIXED também na coluna expansível: com AUTOSIZE, um nome gigante impunha a largura
        # natural do texto e a janela inteira passava de 800 para ~1700 px.
        view.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        view.set_fixed_width(self.EXPANDING_MIN_WIDTH if column.width is None else column.width)
        return view

    def _confirm_row(self, index):
        def checked():
            model = self.get_model()
            return bool(model[index][self._check_index]) if self._check_index is not None and index < len(model) else None
        before = checked()
        requested = PLAYER.requested
        self.on_confirm(index)
        if PLAYER.requested == requested:
            now = checked()
            PLAYER.play("select" if now == before else "check_on" if now else "check_off")

    def confirm(self):
        """Sem linha escolhida, só escolhe a primeira."""
        index = self.selected_index()
        if index is not None:
            self.row_activated(Gtk.TreePath.new_from_indices([index]), self.get_column(0))
        elif len(self.get_model()):
            self.set_cursor(Gtk.TreePath.new_from_indices([0]))

    def selected_index(self):
        model, row = self.get_selection().get_selected()
        return model.get_path(row).get_indices()[0] if row is not None else None

    def _uses_row(self, focus):
        return any(contains(item, focus) for item in self.row_actions)

    def _mark_row_in_use(self, focus):
        """A linha continua escolhida no modelo (Editar volta a ela); só aparece enquanto serve para algo."""
        context = self.get_style_context()
        if contains(self, focus) or self._uses_row(focus):
            context.add_class("row-in-use")
        else:
            context.remove_class("row-in-use")

    def _on_focus_out(self, *_args):
        def clear_if_row_is_not_used():
            window = self.get_toplevel()
            focus = window.get_focus() if isinstance(window, Gtk.Window) else None
            # A janela pode ter sido destruída antes do idle: aí a tabela não tem mais seleção.
            # Só a janela perdeu o foco: na volta, A continua valendo para a mesma linha.
            in_use = focus is self or self._uses_row(focus)
            if not in_use and self.get_selection() is not None:
                self.get_selection().unselect_all()
            return GLib.SOURCE_REMOVE
        GLib.idle_add(clear_if_row_is_not_used)
        return False

    def fit_height(self):
        """Mostra todas as linhas até o limite. Se cabem, a tabela não é uma área rolável dentro da página: não pode
        capturar a roda nem a inércia da rolagem quando o ponteiro passa por cima."""
        if self.get_parent() is not self.scroller:          # destruída antes do idle
            return GLib.SOURCE_REMOVE
        natural = self.get_preferred_height().natural_height
        if self.max_rows is not None:
            self._fit_rows(natural)
        elif self.max_height is not None:
            self._fit_pixels(natural + self.BOTTOM_PAD)
        return GLib.SOURCE_REMOVE

    def _fit_pixels(self, wanted):
        height = max(self.min_height or 0, min(self.max_height, wanted))
        if self.scroller.get_min_content_height() != height:
            self.scroller.set_min_content_height(height)
        fits = wanted <= self.max_height
        self._let_scroll(not fits)
        self.scroller.set_kinetic_scrolling(not fits)

    def _fit_rows(self, natural):
        """Cabeçalho e até `max_rows` linhas inteiras."""
        count = len(self.get_model())
        if not self.get_realized() or not count:
            return
        row = self.get_background_area(Gtk.TreePath.new_from_indices([0]), self.get_column(1)).height
        if row > 0:
            header = max(0, natural - row * count)
            self.scroller.set_min_content_height(header + row * min(count, self.max_rows) + 2)
            self._let_scroll(count > self.max_rows)

    def _let_scroll(self, scrolls):
        policy = Gtk.PolicyType.AUTOMATIC if scrolls else Gtk.PolicyType.NEVER
        if self.scroller.get_policy()[1] != policy:
            self.scroller.set_policy(Gtk.PolicyType.NEVER, policy)
