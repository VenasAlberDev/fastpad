"""A fileira de categorias, com a escolhida no centro: a do menu rápido e a de "Todos os aplicativos"."""
from __future__ import annotations

import math
import time

from ui.common import timers
from ui.components.button import Button
from ui.gtk import Gdk, GLib, Gtk, Pango

SLIDE_PACE = 0.03               # segundos: a cada tanto, falta cerca de um terço do caminho
GENERIC_ICON = "application-x-executable"


def show_icon(image, icon, pixels):
    if isinstance(icon, str) or icon is None:
        image.set_from_icon_name(icon or GENERIC_ICON, Gtk.IconSize.DIALOG)
    else:
        image.set_from_gicon(icon, Gtk.IconSize.DIALOG)
    image.set_pixel_size(pixels)


def wheel_steps(box, event, back, forward, move):
    """A roda anda como as setas. `box.wheel` guarda a fração de passo que a roda suave já andou."""
    if event.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.LEFT):
        move(back)
    elif event.direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.RIGHT):
        move(forward)
    elif event.direction == Gdk.ScrollDirection.SMOOTH:     # o que a área rolável recebe de um mouse de verdade
        delta = event.delta_y or event.delta_x
        box.wheel = delta + (box.wheel if box.wheel * delta > 0 else 0.0)      # inverter recomeça a conta
        steps = int(abs(box.wheel) + 1e-6)
        box.wheel -= math.copysign(steps, delta)
        for _step in range(steps):
            move(forward if delta > 0 else back)
    return True


class CategoryCell(Button):
    sound = "select"

    def __init__(self, category, on_click, sizes, small):
        size, pixels = (sizes.menu_rail_cell, sizes.menu_rail_icon) if small else (sizes.rail_cell, sizes.rail_icon)
        super().__init__(on_click=on_click, style="category-cell", size=size, focusable=False)
        if small:
            self.get_style_context().add_class("small")
        self.set_relief(Gtk.ReliefStyle.NONE)
        if isinstance(category.icon, str) and not Gtk.IconTheme.get_default().has_icon(category.icon):
            image = Gtk.Label(label=category.name[:1].upper())      # não escolhido, ou ausente deste tema
            image.get_style_context().add_class("rail-letter")
            image.set_size_request(-1, pixels)
        else:
            image = Gtk.Image()
            show_icon(image, category.icon, pixels)
        label = Gtk.Label(label=category.name)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_max_width_chars(16)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2 if sizes.compact or small else 6)
        content.set_valign(Gtk.Align.CENTER)
        content.pack_start(image, False, False, 0)
        content.pack_start(label, False, False, 0)
        self.add(content)


class CategoryRail(Gtk.ScrolledWindow):
    """`on_click(posição)` atende o clique; `on_step("left" ou "right")`, a roda do mouse. Quem escolhe é o dono, com `choose`.
    `row` é o que vai na tela: a fileira entre os botões que trocam de categoria (`set_keys`). `small` é a do menu rápido."""
    KEY_ROOM = 56                   # largura de cada ponta, com o botão e a folga

    def __init__(self, categories, width, on_click, on_step, sizes, small=False):
        super().__init__()
        self.index, self.wheel = 0, 0.0
        self.cell_width, height = sizes.menu_rail_cell if small else sizes.rail_cell
        self._slide_source = None
        self.cells = [CategoryCell(category, lambda _cell, i=index: on_click(i), sizes, small)
                      for index, category in enumerate(categories)]
        # Com poucas categorias, só o que elas ocupam indo de ponta a ponta: os botões ficam perto delas.
        width = min(width - 2 * self.KEY_ROOM, (2 * len(self.cells) - 1) * self.cell_width)
        strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        margin = max(0, (width - self.cell_width) // 2)         # a primeira e a última também chegam ao centro
        strip.set_margin_start(margin)
        strip.set_margin_end(margin)
        for cell in self.cells:
            strip.pack_start(cell, False, False, 0)
        self.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER)
        self.set_size_request(width, height)
        self.get_style_context().add_class("category-rail")
        self.add(strip)
        self.connect("scroll-event", lambda rail, event: wheel_steps(rail, event, "left", "right", on_step))
        self.get_hadjustment().connect("changed", lambda *_args: self._slide_source or self._slide(False))
        self.connect("destroy", lambda *_args: self._stop())
        self._mark()
        self.keys = (Gtk.Label(), Gtk.Label())
        self.row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.row.set_halign(Gtk.Align.CENTER)           # numa janela mais larga, o centro continua o dela
        for item in (self.keys[0], self, self.keys[1]):
            self.row.pack_start(item, False, False, 0)
        same_width = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)       # senão a fileira sai do centro
        for key in self.keys:
            same_width.add_widget(key)
            key.get_style_context().add_class("button-glyph")
            key.set_valign(Gtk.Align.CENTER)

    def set_keys(self, previous, following):
        self.keys[0].set_text(previous)
        self.keys[1].set_text(following)

    def choose(self, index, animate=True):
        """False se já era a escolhida, ou se estava na ponta."""
        index = max(0, min(len(self.cells) - 1, index))
        if index == self.index:
            return False
        self.index = index
        self._mark()
        self._slide(animate)
        return True

    def set_focused(self, focused):
        context = self.get_style_context()
        (context.add_class if focused else context.remove_class)("focused")

    def _mark(self):
        for index, cell in enumerate(self.cells):
            context = cell.get_style_context()
            (context.add_class if index == self.index else context.remove_class)("selected")

    @property
    def sliding(self):
        return self._slide_source is not None

    def _slide(self, animate=True):
        """Leva a escolhida ao centro. Um passo novo só muda o destino do movimento em curso: se ele recomeçasse, com a
        tecla segurada (um passo a cada 30 ms) o trilho ficaria para trás."""
        adjustment = self.get_hadjustment()
        if not animate or not self.get_mapped():
            self._stop()
            adjustment.set_value(self.index * self.cell_width)
            return
        if self._slide_source is not None:
            return
        last = time.monotonic()

        def step():
            nonlocal last
            now = time.monotonic()
            elapsed, last = now - last, now
            target = self.index * self.cell_width
            left = (target - adjustment.get_value()) * math.exp(-elapsed / SLIDE_PACE)
            if abs(left) >= 1.0:
                adjustment.set_value(target - left)
                return GLib.SOURCE_CONTINUE
            adjustment.set_value(target)
            self._slide_source = None
            return GLib.SOURCE_REMOVE
        self._slide_source = GLib.timeout_add(16, step)

    def _stop(self):
        self._slide_source = timers.cancel(self._slide_source)
