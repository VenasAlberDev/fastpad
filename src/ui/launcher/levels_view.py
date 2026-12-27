"""O desenho da aba Tela e som: as opções das telas no meio, uma linha sob a outra, e as barras do brilho e do som à esquerda
delas. Não conhece o Launcher."""
from __future__ import annotations

import math

import cairo

from i18n import _
from paths import icons_dir
from system import brightness, sound
from ui.common.display_choice import rate_text, scale_text, size_text
from ui.components.button import Button
from ui.components.slider import Slider
from ui.gtk import Gio, GLib, Gtk, Pango

BARS = ("brightness", "tv-light", "volume", "tv-volume")
PAIRS = {"more-light": ("brightness", "tv-light"), "more-sound": ("volume", "tv-volume")}      # a seta: a barra de sempre, a que ela abre
ASIDE = ("brightness", "tv-light", "more-light", "volume", "tv-volume", "more-sound")           # da esquerda para a direita
VALUES = ("monitor", "primary", "size", "rate", "scale")
ACTIONS = ("apply", "reset")
OPTIONS = ("modes", *VALUES, *ACTIONS)          # de cima para baixo; Redefinir fica à parte, no canto de baixo
WIDTH, COMPACT_WIDTH = 600, 400
BAR_WIDTH, COMPACT_BAR_WIDTH = 44, 36
ARROW_WIDTH, COMPACT_ARROW_WIDTH = 14, 12
ROOM, COMPACT_ROOM = 848, 588                  # a largura que a janela dá à aba
TV_STRIDE = 2                                   # na TV, 10% de uma vez é muito som
ROW_HEIGHT, COMPACT_ROW_HEIGHT = 38, 32
NAME_WIDTH, COMPACT_NAME_WIDTH = 170, 140
MODE_ICON, COMPACT_MODE_ICON = 60, 39
ICON_SIZE = (28, 26)


def scale_row(connector):
    """A linha da escala de uma tela, quando cada uma tem a sua."""
    return f"scale:{connector}"


def paint_sun(cr):
    cr.arc(0, 0, 3.6, 0, 2 * math.pi)
    cr.stroke()
    for step in range(8):
        angle = step * math.pi / 4
        cr.move_to(6.4 * math.cos(angle), 6.4 * math.sin(angle))
        cr.line_to(8.4 * math.cos(angle), 8.4 * math.sin(angle))
    cr.stroke()


def paint_numbered(cr, paint, number):
    """Com as duas barras abertas, o número pequeno embaixo diz de qual é cada uma: 1, a do computador; 2, a da TV."""
    if not number:
        return paint(cr)
    cr.save()
    cr.translate(-2.6, -1)
    paint(cr)
    cr.restore()
    cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.5)
    cr.move_to(5.2, 9.2)
    cr.show_text(str(number))


def paint_speaker(cr, muted):
    for x, y in ((-8, -2.6), (-5, -2.6), (-1, -6.4), (-1, 6.4), (-5, 2.6), (-8, 2.6)):
        cr.line_to(x, y)
    cr.close_path()
    cr.fill_preserve()
    cr.stroke()
    if muted:
        for start in (-3, 3):
            cr.move_to(3, start)
            cr.line_to(8.4, -start)
    else:
        for radius in (4.2, 7.6):
            cr.new_sub_path()
            cr.arc(0.6, 0, radius, -math.pi / 4, math.pi / 4)
    cr.stroke()


def _icon(paint):
    area = Gtk.DrawingArea()
    area.set_size_request(*ICON_SIZE)

    def draw(_area, cr):
        context = area.get_style_context()
        color = context.get_color(context.get_state())
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.translate(area.get_allocated_width() / 2, area.get_allocated_height() / 2)
        cr.scale(1.3, 1.3)
        cr.set_line_width(1.6)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        paint(cr)
        return False
    area.connect("draw", draw)
    return area


def _set_class(widget, name, on):
    context = widget.get_style_context()
    (context.add_class if on else context.remove_class)(name)


class ValueRow(Gtk.Box):
    """Nome e valor entre duas setas, que somem na ponta da lista. `on_step(-1 ou 1)` no clique de uma delas."""

    def __init__(self, name, name_width, on_step):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.name_label = label = Gtk.Label(label=name, xalign=0)
        label.set_size_request(name_width, -1)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_max_width_chars(1)                # um nome comprido não alarga a linha
        self.value_label = Gtk.Label()
        self.value_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.arrows = tuple(Button(text, lambda _button, step=step: on_step(step), style="level-arrow", focusable=False)
                            for text, step in (("‹", -1), ("›", 1)))
        self.pack_start(label, False, False, 0)
        self.pack_start(self.arrows[0], False, False, 0)
        self.pack_start(self.value_label, True, True, 0)
        self.pack_start(self.arrows[1], False, False, 0)

    def show_value(self, text, before, after):
        self.value_label.set_text(text)
        for arrow, more in zip(self.arrows, (before, after)):
            arrow.set_opacity(1 if more else 0)     # escondida, a linha se rearrumaria
            arrow.set_sensitive(more)


class LevelsView(Gtk.Box):
    """`on_change(tipo, porcentagem)` quando a pessoa mexe numa barra; `on_display(linha, valor)` quando clica nas das telas:
    -1 ou 1 numa seta, o modo num deles, None em Aplicar e em Redefinir; `on_more(seta)` na que abre e fecha a segunda barra."""

    def __init__(self, on_change, on_display, on_more, compact=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.get_style_context().add_class("levels")
        _set_class(self, "compact", compact)
        self._on_change, self._on_display, self._filling = on_change, on_display, False
        self.muted = {"volume": False, "tv-volume": False}
        self._size = (COMPACT_WIDTH, COMPACT_ROW_HEIGHT) if compact else (WIDTH, ROW_HEIGHT)
        self._bar_width = COMPACT_BAR_WIDTH if compact else BAR_WIDTH
        self._arrow_width = COMPACT_ARROW_WIDTH if compact else ARROW_WIDTH
        self._room = COMPACT_ROOM if compact else ROOM
        self._name_width = COMPACT_NAME_WIDTH if compact else NAME_WIDTH
        self._mode_icon = COMPACT_MODE_ICON if compact else MODE_ICON
        self._marked = None
        self.bars = {"brightness": Slider(100, brightness.LOWEST, 100, stride=10, vertical=True),
                     "tv-light": Slider(100, 0, 100, stride=10, vertical=True),
                     "volume": Slider(0, 0, sound.HIGHEST, stride=10, mark=100, vertical=True),
                     "tv-volume": Slider(0, 0, 100, stride=TV_STRIDE, vertical=True)}
        self._open = set()                          # as setas com a segunda barra à vista
        self._icons = {kind: self._bar_icon(kind, more, number) for more, pair in PAIRS.items() for number, kind in enumerate(pair, 1)}
        self._can_choose_mode = False
        self.mode_buttons = {}                      # Arrangement -> Button
        self.scale_rows = []                        # as linhas `scale_row` que existem agora
        names = {"monitor": _("Monitor"), "primary": _("Use as the main one"), "size": _("Resolution"),
                 "rate": _("Refresh rate"), "scale": _("Scale")}
        self.rows = {**{item: self._more_button(item, on_more) if item in PAIRS else self._bar_column(item) for item in ASIDE},
                     "modes": Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, homogeneous=True),
                     **{item: ValueRow(names[item], self._name_width, lambda step, item=item: on_display(item, step)) for item in VALUES},
                     "apply": Button(_("Apply"), lambda _button: on_display("apply", None), focusable=False),
                     "reset": Button(_("Reset"), lambda _button: on_display("reset", None), focusable=False)}
        reset = self.rows["reset"]
        self._list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self._bars = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for item, row in self.rows.items():
            if row is reset:
                continue
            _set_class(row, "display-modes", item == "modes")
            _set_class(row, "level-bar", item in BARS)
            size = (self._bar_width, -1) if item in BARS else (self._arrow_width, -1) if item in PAIRS else self._size
            self._place(row, self._bars if item in ASIDE else self._list, size)
        if not compact:
            self.rows["more-light"].set_margin_end(6)       # a seta é do sol, e não do alto-falante
        self._scroller = Gtk.ScrolledWindow()
        self._scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._scroller.add(self._list)
        self._other_side = Gtk.Box()                # do tamanho das barras, para as opções ficarem no meio
        self._other_side.set_no_show_all(True)
        self._sides = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        for side in (self._bars, self._other_side):
            self._sides.add_widget(side)
        # A linha que acabou de aparecer só tem lugar depois que a lista se rearruma, e aí o tamanho dela muda.
        self._scroller.get_vadjustment().connect("changed", lambda _area: GLib.idle_add(self._reveal))
        self._columns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8 if compact else 12)
        self._columns.set_halign(Gtk.Align.CENTER)
        self._columns.pack_start(self._bars, False, False, 0)
        self._columns.pack_start(self._scroller, False, False, 0)
        self._columns.pack_start(self._other_side, False, False, 0)
        self.pack_start(self._columns, True, True, 0)
        self.status_label = Gtk.Label()
        self.status_label.get_style_context().add_class("level-status")
        self.status_label.set_line_wrap(True)
        self.status_label.set_justify(Gtk.Justification.CENTER)
        bottom.set_center_widget(self.status_label)
        _set_class(reset, "level-reset", True)
        reset.set_valign(Gtk.Align.END)
        self._place(reset, bottom, (-1, -1), at_end=True)
        self.pack_end(bottom, False, False, 0)

    @staticmethod
    def _place(row, box, size, at_end=False):
        row.get_style_context().add_class("level-row")
        row.set_size_request(*size)
        row.show_all()
        row.set_no_show_all(True)                   # só aparece o que o sistema deixa mudar
        row.hide()
        (box.pack_end if at_end else box.pack_start)(row, False, False, 0)

    def _bar_icon(self, kind, more, number):
        paint = (lambda cr: paint_speaker(cr, self.muted[kind])) if kind in self.muted else paint_sun
        return _icon(lambda cr: paint_numbered(cr, paint, number if more in self._open else 0))

    @staticmethod
    def _more_button(item, on_more):
        button = Button("›", lambda _button: on_more(item), style="level-more", focusable=False)
        button.set_valign(Gtk.Align.START)
        return button

    def _bar_column(self, kind):
        bar = self.bars[kind]
        bar.set_can_focus(False)                    # a seleção do Launcher é dele, e não o foco do GTK
        bar.set_halign(Gtk.Align.CENTER)
        bar.connect("value-changed", self._changed, kind)
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        row.pack_start(self._icons[kind], False, False, 0)
        row.pack_start(bar, True, True, 0)
        return row

    def _changed(self, bar, kind):
        if not self._filling:
            self._on_change(kind, bar.percent)

    def show_levels(self, levels, opened=()):
        """`levels`: tipo -> porcentagem ou `sound.Level`, só dos que há. A barra da TV sozinha fica à vista; com a do computador,
        aparece se a seta dela está em `opened`."""
        self._filling = True
        try:
            for kind in BARS:
                level = levels.get(kind)
                if level is not None:
                    self.bars[kind].set_value(level.percent if kind in self.muted else level)
        finally:
            self._filling = False
        self._open = set()
        for more, (first, second) in PAIRS.items():
            both = levels.get(first) is not None and levels.get(second) is not None
            if both and more in opened:
                self._open.add(more)
            self.rows[first].set_visible(levels.get(first) is not None)
            self.rows[second].set_visible(levels.get(second) is not None and (not both or more in opened))
            self.rows[more].set_visible(both)
            self.rows[more].set_label("‹" if more in self._open else "›")
        for kind in self.muted:
            self.muted[kind] = levels.get(kind) is not None and levels[kind].muted
            _set_class(self.rows[kind], "muted", self.muted[kind])
        self._name_bars()
        taken = self._bars.get_preferred_width()[0]
        free = self._room - self._size[0] - 2 * self._columns.get_spacing() - taken
        self._sides.set_mode(Gtk.SizeGroupMode.HORIZONTAL if taken <= free else Gtk.SizeGroupMode.NONE)
        self._other_side.set_size_request(0 if taken <= free else max(0, free), -1)
        self._other_side.set_visible(free > 0)      # com muitas barras, as opções saem do meio

    def _name_bars(self):
        light, sound_open = "more-light" in self._open, "more-sound" in self._open
        for kind, name in (("brightness", _("Brightness of the laptop") if light else _("Brightness")),
                           ("tv-light", _("Brightness of the TV") if light else _("Brightness")),
                           ("volume", _("Sound of the computer") if sound_open else _("Sound")),
                           ("tv-volume", _("Sound of the TV"))):
            self.rows[kind].set_tooltip_text(name)
            self._icons[kind].queue_draw()
        for more, name, is_open in (("more-light", _("Brightness of the TV"), light), ("more-sound", _("Sound of the TV"), sound_open)):
            self.rows[more].set_tooltip_text(_("Hide") if is_open else name)

    # --- as telas
    def show_displays(self, choice):
        """`choice`: um `DisplayChoice`; sem o estado das telas (fora do Cinnamon), nenhuma linha delas aparece."""
        known = choice is not None and choice.state is not None
        options, active = (choice.arrangements(), choice.active()) if known else ([], [])
        modes = choice.shown_arrangements() if known else []
        self._show_modes(choice, modes, options)
        self._can_choose_mode = bool(options)
        own = choice.own_scales if known else []
        self._make_scale_rows(own)
        shown = {"modes": bool(modes), "monitor": len(active) > 1, "primary": known and choice.offers_primary, "scale": known and not own}
        for item in (*OPTIONS, *self.scale_rows):
            self.rows[item].set_visible(shown.get(item, known))
        if not known:
            return
        place = active.index(choice.editing) if active else 0
        for item, texts, index in (("monitor", [choice.name(each) for each in active], place),
                                   ("size", [size_text(size) for size in choice.sizes], choice.size_index),
                                   ("rate", [rate_text(mode.rate) for mode in choice.modes], choice.rate_index),
                                   ("scale", [scale_text(scale) for scale in choice.scales], choice.scale_index)):
            self.rows[item].show_value(texts[index] if texts else "—", index > 0, index < len(texts) - 1)
        self.rows["scale"].name_label.set_text(_("Scale: all screens") if len(active) > 1 else _("Scale"))
        for connector, item in zip(own, self.scale_rows):
            scales, index = choice.scales_of(connector)
            row, name = self.rows[item], _("Scale: {monitor}").format(monitor=choice.name(connector))
            row.name_label.set_text(name)
            row.name_label.set_tooltip_text(name)
            row.show_value(scale_text(scales[index]), index > 0, index < len(scales) - 1)
        self.rows["primary"].show_value(_("Yes") if choice.is_primary else _("No"), False, not choice.is_primary)
        _set_class(self.rows["apply"], "ready", choice.can_apply)

    def _make_scale_rows(self, connectors):
        wanted = [scale_row(each) for each in connectors]
        if wanted == self.scale_rows:
            return
        for item in self.scale_rows:
            self.rows.pop(item).destroy()
        self.scale_rows = wanted
        for index, item in enumerate(wanted):
            row = self.rows[item] = ValueRow("", self._name_width, lambda step, item=item: self._on_display(item, step))
            self._place(row, self._list, self._size)
            self._list.reorder_child(row, OPTIONS.index("apply") + index)

    def _show_modes(self, choice, options, possible):
        """`possible`: os que se podem escolher; os outros aparecem desativados."""
        labels = [choice.mode_text(option) for option in options]
        if list(self.mode_buttons) != options or labels != [each.get_tooltip_text() for each in self.mode_buttons.values()]:
            for old in self.rows["modes"].get_children():
                old.destroy()
            self.mode_buttons = {option: self._mode_button(option, label, choice.mode_icon(option)) for option, label in zip(options, labels)}
        for option, button in self.mode_buttons.items():
            _set_class(button, "current", option == choice.arrangement)
            _set_class(button, "in-use", option == choice.in_use)
            _set_class(button, "asleep", choice.wakes_tv(option))
            button.set_sensitive(option in possible)

    def _mode_button(self, option, label, icon):
        image = Gtk.Image.new_from_gicon(Gio.FileIcon.new(Gio.File.new_for_path(str(icons_dir() / icon))), Gtk.IconSize.DIALOG)
        image.set_pixel_size(self._mode_icon)
        name = Gtk.Label(label=label)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_max_width_chars(1)                 # fica com o espaço que há: um nome comprido não alarga as linhas
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.pack_start(image, False, False, 0)
        content.pack_start(name, False, False, 0)
        button = Button(on_click=lambda _button: self._on_display("modes", option), style="display-mode", tooltip=label, focusable=False)
        button.add(content)
        button.show_all()
        self.rows["modes"].pack_start(button, True, True, 0)
        return button

    def show_status(self, text):
        if self.status_label.get_text() != text:
            self.status_label.set_text(text)

    # --- a seleção
    def columns(self):
        """Da esquerda para a direita, o que há em cada coluna, de cima para baixo: uma por barra ou seta e a das opções. Os modos ficam de
        fora se não há o que escolher."""
        options = (*(("modes",) if self._can_choose_mode else ()), *VALUES, *self.scale_rows, *ACTIONS)
        columns = [[item for item in column if self.rows[item].get_visible()] for column in (*((item,) for item in ASIDE), options)]
        return [column for column in columns if column]

    def usable(self):
        return [item for column in self.columns() for item in column]

    def mark(self, chosen):
        for item, row in self.rows.items():
            _set_class(row, "selected", item == chosen)
        if chosen != self._marked:                  # senão, desfaria a rolagem feita com o mouse
            self._marked = chosen
            self._reveal()

    def _reveal(self):
        row = self.rows.get(self._marked)
        if row is not None and row.get_parent() is self._list and row.get_mapped():
            place, top = row.get_allocation(), self._list.get_allocation().y
            self._scroller.get_vadjustment().clamp_page(place.y - top, place.y - top + place.height)
        return GLib.SOURCE_REMOVE
