"""A aba "Todos os aplicativos": categorias em linha e, embaixo, os programas da escolhida, como na XMB do PS3."""
from __future__ import annotations

from i18n import _
from input.sounds import navigation_event
from system.sounds import PLAYER
from ui.common import timers
from ui.components.button import Button
from ui.gtk import Gdk, GLib, Gtk, Pango
from ui.launcher.category_rail import CategoryRail, show_icon, wheel_steps


class ProgramRow(Button):
    sound = None        # como o cartão: soa o que ele faz

    def __init__(self, on_click, sizes):
        super().__init__(on_click=on_click, style="program-row", size=(-1, sizes.row), focusable=False)
        self.icon_size = sizes.row_icon
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.program = None
        self.image = Gtk.Image()
        self.name_label = Gtk.Label(xalign=0)
        self.name_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.mark = Gtk.Label(label=_("In the quick menu"))
        self.mark.get_style_context().add_class("program-mark")
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        content.pack_start(self.image, False, False, 0)
        content.pack_start(self.name_label, True, True, 0)
        content.pack_start(self.mark, False, False, 0)
        self.add(content)

    def show_program(self, program, selected=False, in_menu=False):
        if program is not self.program:
            self.program = program
            if program is not None:
                show_icon(self.image, program.icon, self.icon_size)
                self.name_label.set_text(program.name)
        self.set_opacity(0.0 if program is None else 1.0)       # sem programa, a linha guarda o lugar
        self.mark.set_opacity(1.0 if in_menu else 0.0)
        context = self.get_style_context()
        (context.add_class if selected else context.remove_class)("selected")


class ProgramsView(Gtk.Box):
    """`in_menu(programa)` diz se ele já está no menu rápido; `on_open(programa)` atende ao clique."""

    def __init__(self, categories, width, in_menu, on_open, sizes):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4 if sizes.compact else 10)
        self.categories, self.in_menu, self.on_open = categories, in_menu, on_open
        self.places = {}                    # categoria -> programa em que ela ficou
        self._message_source = None
        self.asking = False                 # o aviso à vista é uma pergunta sobre o programa escolhido
        self.rail = CategoryRail(categories, width, self.choose_category, self.move, sizes)
        self.pack_start(self.rail.row, False, False, 0)
        # São sempre as mesmas linhas, com o conteúdo trocado: só elas carregam ícone.
        self.rows = [ProgramRow(self._row_clicked, sizes) for _row in range(sizes.rows)]
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1 if sizes.compact else 3)
        listing.set_halign(Gtk.Align.CENTER)
        listing.set_size_request(min(640, width), -1)
        for row in self.rows:
            listing.pack_start(row, False, False, 0)
        self.pack_start(self._scrollable(listing, "up", "down"), True, True, 0)
        self.status = Gtk.Label()
        self.status.get_style_context().add_class("program-status")
        self.pack_start(self.status, False, False, 0)
        self.connect("destroy", lambda *_args: self._stop())
        self.refresh()

    # --- o que está escolhido
    @property
    def cells(self):
        return self.rail.cells

    @property
    def category_index(self):
        return self.rail.index

    @property
    def category(self):
        return self.categories[self.category_index] if self.categories else None

    @property
    def index(self):
        return self.places.get(self.category.id, 0) if self.category else 0

    @property
    def selected(self):
        return self.category.programs[self.index] if self.category else None

    def move(self, direction):
        """Um passo, com o som dele; False se já estava na ponta."""
        moved = self._step(direction)
        if moved:
            PLAYER.play(navigation_event(direction))
        return moved

    def _step(self, direction):
        if not self.category:
            return False
        if direction in ("left", "right"):
            return self.choose_category(self.category_index + (1 if direction == "right" else -1))
        last = len(self.category.programs) - 1
        index = max(0, min(last, self.index + (1 if direction == "down" else -1)))
        if index == self.index:
            return False
        self.places[self.category.id] = index
        self.refresh()
        return True

    def choose_category(self, index, animate=True):
        if not self.rail.choose(index, animate):
            return False
        self.refresh()
        return True

    def restore(self, category_id, places):
        """Volta ao ponto em que a tela estava."""
        self.places = dict(places)
        ids = [category.id for category in self.categories]
        for category in self.categories:
            self.places[category.id] = min(self.places.get(category.id, 0), len(category.programs) - 1)
        if category_id in ids:
            self.choose_category(ids.index(category_id), animate=False)
        self.refresh()

    # --- desenho
    def refresh(self):
        if self.asking:                     # mudou o programa: a pergunta era sobre o outro
            self._message_source = timers.cancel(self._message_source)
            self.asking = False
        programs = self.category.programs if self.category else []
        first = max(0, min(self.index - len(self.rows) // 2, len(programs) - len(self.rows)))
        for offset, row in enumerate(self.rows):
            position = first + offset
            program = programs[position] if position < len(programs) else None
            row.show_program(program, program is not None and position == self.index,
                             program is not None and self.in_menu(program))
        if self._message_source is None:
            self._show_position()

    def _show_position(self):
        if self.category:
            self.status.set_text(f"{self.index + 1} / {len(self.category.programs)}")
        else:
            self.status.set_text(_("No installed application was found."))

    def show_message(self, text, seconds=3, asking=False):
        """Um aviso no lugar da posição, por alguns segundos."""
        timers.cancel(self._message_source)
        self.status.set_text(text)
        self.asking = asking

        def restore():
            self._message_source = None
            self.asking = False
            self._show_position()
            return GLib.SOURCE_REMOVE
        self._message_source = GLib.timeout_add(int(seconds * 1000), restore)

    def _stop(self):
        self._message_source = timers.cancel(self._message_source)

    # --- mouse
    def _row_clicked(self, row):
        if row.program is None:
            return
        self.places[self.category.id] = self.category.programs.index(row.program)
        self.refresh()
        self.on_open(row.program)

    def _scrollable(self, child, back, forward):
        box = Gtk.EventBox()                # com janela própria: sem ela, a roda sobre um botão não chega aqui
        box.wheel = 0.0
        box.add_events(Gdk.EventMask.SCROLL_MASK)
        box.connect("scroll-event", lambda each, event: wheel_steps(each, event, back, forward, self.move))
        box.add(child)
        return box
