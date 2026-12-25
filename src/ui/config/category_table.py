"""A tabela das categorias do menu rápido: em cada linha, os botões que agem sobre ela; embaixo, sempre à vista, o de adicionar."""
from __future__ import annotations

from gi.repository import Gio

import paths
from i18n import _
from ui.common import timers
from ui.components.button import Button
from ui.components.component import contains, on_focus_moved
from ui.gtk import GLib, Gtk, Pango

ICON_SIZE, EYE_SIZE = 20, 26
EYE_OPEN, EYE_CLOSED = 0, 4             # os quadros em SVG: eye-0 (aberto) a eye-4 (fechado)
EYE_FRAME_MS = 35
SLIDE_SECONDS = 0.2


def _icon(name):
    # O sufixo "-symbolic" faz o GTK pintar o desenho com a cor do texto do botão.
    return Gio.FileIcon.new(Gio.File.new_for_path(str(paths.icons_dir() / "actions" / f"{name}-symbolic.svg")))


class IconButton(Button):
    """`label` diz o que ele faz: na dica do mouse, para leitores de tela e na legenda da tabela."""

    def __init__(self, icon, label, on_click, bare=False):
        super().__init__(on_click=lambda _button: on_click(), style="bare-button" if bare else "row-button")
        self.image = Gtk.Image()
        self.image.set_pixel_size(ICON_SIZE)
        self.add(self.image)
        self.set_valign(Gtk.Align.CENTER)
        self.show_icon(icon)
        self.describe(label)

    def show_icon(self, name):
        self.image.set_from_gicon(_icon(name), Gtk.IconSize.BUTTON)

    def describe(self, label):
        self.label = label
        self.set_tooltip_text(label)
        self.get_accessible().set_name(label)


class EyeButton(IconButton):
    def __init__(self, shown, on_click):
        self.frame, self.goal, self.source = None, None, None
        super().__init__(f"eye-{EYE_OPEN if shown else EYE_CLOSED}", "", on_click, bare=True)
        self.image.set_pixel_size(EYE_SIZE)
        self.frame = EYE_OPEN if shown else EYE_CLOSED
        self.connect("destroy", lambda *_args: self._stop())
        self.set_open(shown)

    def _stop(self):
        self.source = timers.cancel(self.source)

    def set_open(self, shown):
        """Abre ou fecha de onde está: apertar de novo no meio do caminho só inverte o sentido."""
        self.goal = EYE_OPEN if shown else EYE_CLOSED
        self.describe(_("Hide") if shown else _("Show"))
        if self.source is None and self.frame != self.goal:
            self.source = GLib.timeout_add(EYE_FRAME_MS, self._step)

    def _step(self):
        if self.frame != self.goal:
            self.frame += 1 if self.goal > self.frame else -1
            self.show_icon(f"eye-{self.frame}")
        if self.frame != self.goal:
            return GLib.SOURCE_CONTINUE
        self.source = None
        return GLib.SOURCE_REMOVE


class CategoryRow(Gtk.Box):
    """`fixed`: vem com o FastPad; só tem o olho."""

    def __init__(self, table, identifier, name, icon, shown, fixed):
        super().__init__()
        self.get_style_context().add_class("table-row")
        self.set_size_request(-1, CategoryTable.ROW_HEIGHT)
        self.identifier, self.icon, self.shown, self.fixed = identifier, icon, shown, fixed
        self.eye = EyeButton(shown, lambda: table.on_toggle(self))
        self.name_label = Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.count_label = Gtk.Label()
        arrows = Gtk.Box()
        end = Gtk.Box()
        self.edit = self.up = self.down = self.remove = None
        if not fixed:
            self.edit = IconButton("edit", _("Edit"), lambda: table.on_edit_row(self), bare=True)
            self.up = IconButton("move-up", _("Move up"), lambda: table.on_move(self, -1), bare=True)
            self.down = IconButton("move-down", _("Move down"), lambda: table.on_move(self, 1), bare=True)
            self.remove = IconButton("remove", _("Remove"), lambda: table.on_remove_row(self))
            self.edit.get_style_context().add_class("tight-button")
            for button in (self.up, self.down):
                button.get_style_context().add_class("arrow-button")
            pair = Gtk.Box()
            pair.pack_start(self.up, False, False, 0)
            pair.pack_start(self.down, False, False, 0)
            arrows.set_center_widget(pair)
            end.set_center_widget(self.remove)
        table.lay_out(self, self.eye, table.name_cell(self.edit, self.name_label), self.count_label, arrows, end)
        self.dim()

    @property
    def name(self):
        return self.name_label.get_text()

    @property
    def buttons(self):
        return [each for each in (self.eye, self.edit, self.up, self.down, self.remove) if each is not None]

    def dim(self):
        context = self.get_style_context()
        (context.remove_class if self.shown else context.add_class)("dimmed")

    def set_shown(self, shown):
        self.shown = shown
        self.eye.set_open(shown)
        self.dim()


class SlidingRows(Gtk.Box):
    """As linhas, que deslizam até o lugar novo. Só o desenho anda: a ordem, o foco e o clique já valem no lugar novo."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.offsets = {}               # linha -> a que distância do lugar ela é desenhada (pixels), no começo do deslizar
        self.moving = None              # a que o usuário moveu: desenhada por cima, com fundo
        self.started, self.progress, self.tick = None, 1.0, None
        self.connect("destroy", lambda *_args: self.stop())

    def offset(self, row):
        return self.offsets.get(row, 0) * (1 - self.progress) ** 3

    def slide(self, distances, moving=None):
        """Cada linha parte de onde está à vista mais `distances[linha]`: outra troca no meio do caminho continua dali."""
        settings = Gtk.Settings.get_default()
        if settings is None or not settings.get_property("gtk-enable-animations") or not self.get_mapped():
            return
        self.offsets = {row: self.offset(row) + distances.get(row, 0) for row in self.get_children()}
        self.started, self.progress = None, 0.0
        if moving is not None:
            self._mark(moving)
        if self.tick is None:
            self.tick = self.add_tick_callback(self._step)

    def _mark(self, row):
        if self.moving is not None:
            self.moving.get_style_context().remove_class("moving")
        self.moving = row
        if row is not None:
            row.get_style_context().add_class("moving")

    def _step(self, _widget, clock):
        now = clock.get_frame_time() / 1_000_000
        self.started = now if self.started is None else self.started
        self.progress = min(1.0, (now - self.started) / SLIDE_SECONDS)
        self.queue_draw()
        if self.progress < 1:
            return GLib.SOURCE_CONTINUE
        self.tick = None
        self.stop()
        return GLib.SOURCE_REMOVE

    def stop(self):
        if self.tick is not None:
            self.remove_tick_callback(self.tick)
        self.tick, self.offsets, self.progress = None, {}, 1.0
        self._mark(None)

    def do_draw(self, context):
        for row in sorted(self.get_children(), key=lambda each: each is self.moving):
            context.save()
            context.translate(0, round(self.offset(row)))
            self.propagate_draw(row, context)
            context.restore()
        return False


class CategoryTable(Gtk.Box):
    """Para os atalhos da janela (X remove, Y edita, legenda), responde como `ui.components.table.Table`; a linha escolhida é a do foco."""
    ROW_HEIGHT, VISIBLE_ROWS = 52, 5
    EYE_WIDTH, COUNT_WIDTH, ARROWS_WIDTH, END_WIDTH = 46, 120, 92, 64

    def __init__(self, on_add, on_toggle, on_edit, on_move, on_remove):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.get_style_context().add_class("row-table")
        self.on_toggle, self.on_edit_row, self.on_move, self.on_remove_row = on_toggle, on_edit, on_move, on_remove
        self.rows = []
        self.edit_column = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.header = Gtk.Box()
        self.header.get_style_context().add_class("table-header")
        self.lay_out(self.header, Gtk.Box(), self.name_cell(None, Gtk.Label(label=_("Name"), xalign=0)), Gtk.Label(label=_("Applications")),
                     Gtk.Box(), Gtk.Box())
        self.body = SlidingRows()
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.scroller.add(self.body)
        footer = Gtk.Box()
        footer.get_style_context().add_class("table-footer")
        self.add_button = IconButton("add", _("Add category"), on_add)
        slot = Gtk.Box()
        slot.set_size_request(self.EYE_WIDTH, -1)
        slot.set_center_widget(self.add_button)
        footer.pack_start(slot, False, False, 0)
        for part in (self.header, self.scroller, footer):
            self.pack_start(part, False, False, 0)
        for part in (self.header, self.scroller):       # escondidas pelo `_changed`, o `show_all` da janela não entraria nelas
            part.show_all()
        self.hint = Gtk.Label(xalign=0)
        on_focus_moved(self, self._reveal_focused)

    def name_cell(self, edit, label):
        """O nome depois do botão de editar; sem botão (cabeçalho e "Todos"), depois do lugar dele: os nomes ficam alinhados."""
        cell = Gtk.Box(spacing=4)
        place = edit or Gtk.Box()
        self.edit_column.add_widget(place)
        cell.pack_start(place, False, False, 0)
        cell.pack_start(label, True, True, 0)
        return cell

    def lay_out(self, line, eye, name, count, arrows, end):
        """As mesmas colunas no cabeçalho e nas linhas."""
        slot = Gtk.Box()
        slot.set_center_widget(eye)
        for part, width in ((slot, self.EYE_WIDTH), (name, None), (count, self.COUNT_WIDTH), (arrows, self.ARROWS_WIDTH),
                            (end, self.END_WIDTH)):
            if width is not None:
                part.set_size_request(width, -1)
            line.pack_start(part, width is None, True, 0)

    @property
    def created(self):
        return [row for row in self.rows if not row.fixed]

    def append(self, identifier, name, icon="", shown=True, fixed=False):
        row = CategoryRow(self, identifier, name, icon, shown, fixed)
        self.rows.append(row)
        self.body.pack_start(row, False, False, 0)
        row.show_all()
        self._changed()
        return row

    def move(self, row, step):
        """Troca de lugar com a vizinha; o foco vai junto. As fixas não saem do começo."""
        index = self.rows.index(row)
        if row.fixed or not 0 <= index + step < len(self.rows) or self.rows[index + step].fixed:
            return False
        neighbor = self.rows[index + step]
        self.rows.insert(index + step, self.rows.pop(index))
        self.body.reorder_child(row, index + step)
        self._changed()
        # A posição nova, que o GTK só dá às linhas no próximo quadro. O que rolar entra no deslizar: nada salta.
        top = sum(each.get_allocated_height() for each in self.rows[:index + step])
        scrolled = self._scroll_to(top, row.get_allocated_height())
        distances = dict.fromkeys(self.rows, scrolled)
        distances[row] -= step * neighbor.get_allocated_height()
        distances[neighbor] += step * row.get_allocated_height()
        self.body.slide(distances, moving=row)
        return True

    def remove_row(self, row):
        """Se o foco estava nela, passa ao mesmo botão da linha que toma o lugar."""
        window = self.get_toplevel()
        focus = window.get_focus() if isinstance(window, Gtk.Window) else None
        place = next((n for n, button in enumerate(row.buttons) if contains(button, focus)), None)
        index = self.rows.index(row)
        self.body.stop()
        self.rows.remove(row)
        if place is not None:
            following = self.rows[min(index, len(self.rows) - 1)] if self.created else None
            target = self.add_button
            if following is not None:
                target = following.buttons[place] if place < len(following.buttons) else following.eye
                target = target if target.get_sensitive() else following.eye
            target.grab_focus()
        row.destroy()
        self._changed()

    def _changed(self):
        """Só com alguma criada há o que ocultar ou ordenar: sem isso, só o de adicionar."""
        created = self.created
        for part in (self.header, self.scroller):
            part.set_no_show_all(not created)
            part.set_visible(bool(created))
        for row in created:
            first, last = row is created[0], row is created[-1]
            # A que vai ser ligada primeiro: o foco passa a ela se a que o tem vai ser desativada.
            for button, gone, other in sorted(((row.up, first, row.down), (row.down, last, row.up)), key=lambda each: each[1]):
                if gone and button.is_focus():
                    (row.edit if first and last else other).grab_focus()
                button.set_sensitive(not gone)
        fits = len(self.rows) <= self.VISIBLE_ROWS
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER if fits else Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_min_content_height(self.ROW_HEIGHT * min(len(self.rows), self.VISIBLE_ROWS))

    def _reveal_focused(self, focus):
        """O GTK rola só até o botão em foco, e a linha ficaria cortada."""
        row = next((row for row in self.rows if contains(row, focus)), None)
        if row is not None:
            self.reveal(row)

    def _scroll_to(self, top, height):
        """Rola só o que falta para o trecho caber na vista; devolve quanto rolou."""
        adjustment = self.scroller.get_vadjustment()
        before = adjustment.get_value()
        adjustment.clamp_page(top, top + height)
        return adjustment.get_value() - before

    def reveal(self, row):
        """Rola por dentro até a linha, depois que ela ganhar a posição nova."""
        def scroll():
            if row.get_parent() is not None:
                place = row.get_allocation()
                self._scroll_to(place.y, place.height)
            return GLib.SOURCE_REMOVE
        GLib.idle_add(scroll, priority=GLib.PRIORITY_LOW)

    # --- o que a janela pergunta a toda tabela (ui/config/navigation.py) ---

    def focused_row(self):
        window = self.get_toplevel()
        focus = window.get_focus() if isinstance(window, Gtk.Window) else None
        return next((row for row in self.rows if contains(row, focus)), None)

    def selected_index(self):
        row = self.focused_row()
        return self.rows.index(row) if row is not None else None

    def focused_action(self):
        """O que confirmar faz agora, ou None com o foco fora da tabela."""
        row = self.focused_row()
        return next((button.label for button in (*(row.buttons if row else ()), self.add_button) if button.is_focus()), None)

    def on_edit(self):
        self.on_edit_row(self.focused_row())

    def on_remove(self):
        self.on_remove_row(self.focused_row())

    def can_edit(self, index):
        return not self.rows[index].fixed

    can_remove = can_edit
