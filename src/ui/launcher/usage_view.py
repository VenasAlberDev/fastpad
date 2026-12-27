"""O desenho da aba Uso do sistema: três cartões com mostrador, as medidas de baixo e a lista de programas. Não conhece o Launcher."""
from __future__ import annotations

import math
from collections import deque

import cairo

from i18n import _
from system.usage import rules
from ui.components.button import Button
from ui.gtk import GLib, Gtk, Pango

HIGH = 90                           # % em que o mostrador e a barra mudam de cor
WARM, HOT = 75, 90                  # °C
HEAVIEST = 3                        # quantos ícones de programas sob a CPU e a RAM, no nível detalhado
ARC_START, ARC_LENGTH = math.radians(135), math.radians(270)
LIST_WIDTH, COMPACT_LIST_WIDTH = 460, 336
# (janela compacta, forma) -> diâmetro
DIAMETERS = {(False, "simple"): 104, (False, "detailed"): 88, (False, "list"): 62,
             (True, "simple"): 66, (True, "detailed"): 58, (True, "list"): 58}
MOMENTS = 60                        # leituras guardadas para os gráficos: um minuto
QUIET_NETWORK = 100 * 1024          # B/s: abaixo disso, o gráfico da rede não se estica até o alto


def number(value, decimals=0):
    return f"{value:.{decimals}f}".replace(".", _("."))


def percent_text(value, approximate=False):
    return "—" if value is None else f"{'≈ ' if approximate else ''}{number(value)}%"


def size_text(size):
    value, unit = rules.split_unit(size)
    return f"{number(value, 0 if unit == 'B' or value >= 100 else 1)} {unit}"


def rate_text(rate):
    return f"{size_text(rate)}/s"


def used_text(used, total):
    first, second = size_text(used), size_text(total)
    if first.split()[-1] == second.split()[-1]:
        first = first.split()[0]                    # "4,2 de 15,4 GiB"
    return _("{used} of {total}").format(used=first, total=second)


def heat(temperature):
    return "" if temperature is None or temperature < WARM else "hot" if temperature >= HOT else "warm"


def dials(usage):
    """(chave, nome, porcentagem, aproximada?, o que vai em destaque, calor, detalhe) de cada cartão que tem o que mostrar."""
    found = []
    if usage.cpu is not None:
        cpu = usage.cpu
        detail = "" if cpu.frequency is None else f"{number(cpu.frequency / 1e9, 1)} GHz"
        found.append(("cpu", _("CPU"), cpu.percent, False, temperature_text(cpu.temperature), heat(cpu.temperature), detail))
    gpu = rules.main_gpu(usage.gpus)
    if gpu is not None:
        found.append(("gpu", _("GPU"), gpu.percent, gpu.approximate,
                      _("Asleep") if gpu.asleep else temperature_text(gpu.temperature), heat(gpu.temperature), gpu_memory(gpu)))
    if usage.memory is not None:
        memory = usage.memory
        found.append(("memory", _("RAM"), rules.percent_of(memory.used, memory.total), False,
                      size_text(memory.used), "", _("of {total}").format(total=size_text(memory.total))))
    return found


def temperature_text(value):
    return "" if value is None else f"{number(value)} °C"


def gpu_memory(gpu):
    return used_text(gpu.memory_used, gpu.memory_total) if gpu.memory_used is not None and gpu.memory_total else ""


def meters(usage, detailed=False):
    """(chave, nome, valor, porcentagem da barra ou None) do que fica embaixo. No nível simples, só o disco do sistema e a rede."""
    found = []
    for index, disk in enumerate(usage.disks if detailed else usage.disks[:1]):
        percent = rules.percent_of(disk.used, disk.total)
        name = _("Disk · {path}").format(path=disk.path) if detailed and len(usage.disks) > 1 else _("Disk")
        free = _("{size} free").format(size=size_text(max(0, disk.total - disk.used)))
        found.append((f"disk{index}", name, free, percent))
    if usage.network is not None:
        found.append(("network", _("Network"), f"↓ {rate_text(usage.network.incoming)}  ↑ {rate_text(usage.network.outgoing)}", None))
    if detailed:
        if usage.disk_flow is not None:
            found.append(("disk-flow", _("Reads · writes"),
                          f"{rate_text(usage.disk_flow.incoming)} · {rate_text(usage.disk_flow.outgoing)}", None))
        if usage.memory is not None and usage.memory.swap_total:
            memory = usage.memory
            found.append(("swap", _("Swap"), size_text(memory.swap_used), rules.percent_of(memory.swap_used, memory.swap_total)))
        main = rules.main_gpu(usage.gpus)
        for index, gpu in enumerate(gpu for gpu in usage.gpus if gpu is not main):
            found.append((f"gpu{index}", _("GPU · {name}").format(name=gpu.name),
                          _("Asleep") if gpu.asleep else percent_text(gpu.percent, gpu.approximate), gpu.percent or 0))
    return found


def _label(style, align=0.0, text=""):
    label = Gtk.Label(label=text)
    label.get_style_context().add_class(style)
    label.set_xalign(align)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    return label


def _mark(widget, name, on):
    context = widget.get_style_context()
    (context.add_class if on else context.remove_class)(name)


class Arc(Gtk.DrawingArea):
    """Três quartos de volta: o trilho apagado e, por cima, a parte usada, na cor do texto do estilo."""
    fraction = 0.0

    def __init__(self):
        super().__init__()
        self.get_style_context().add_class("usage-arc")
        self.connect("draw", self._draw)

    def show_fraction(self, fraction):
        self.fraction = fraction
        self.queue_draw()

    def _draw(self, _area, cr):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        context = self.get_style_context()
        color = context.get_color(context.get_state())
        line = max(8.0, min(width, height) * 0.075)
        radius = (min(width, height) - line) / 2
        cr.set_line_width(line)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for alpha, length in ((0.18, 1.0), (1.0, self.fraction)):
            if length > 0:
                cr.set_source_rgba(color.red, color.green, color.blue, alpha)
                cr.new_path()
                cr.arc(width / 2, height / 2, radius, ARC_START, ARC_START + ARC_LENGTH * length)
                cr.stroke()
        return False


class History(Gtk.DrawingArea):
    """O último minuto: a linha e, por baixo, a área apagada, na cor do texto do estilo."""

    def __init__(self):
        super().__init__()
        self.get_style_context().add_class("usage-arc")
        self.values, self.top = (), 100.0
        self.connect("draw", self._draw)

    def show_values(self, values, top=100.0):
        self.values, self.top = tuple(values), top
        self.queue_draw()

    def _draw(self, _area, cr):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        context = self.get_style_context()
        color = context.get_color(context.get_state())
        cr.set_source_rgba(color.red, color.green, color.blue, 0.18)
        cr.rectangle(0, height - 1, width, 1)
        cr.fill()
        if len(self.values) < 2:
            return False
        step = width / (MOMENTS - 1)
        first = width - step * (len(self.values) - 1)
        for index, value in enumerate(self.values):
            cr.line_to(first + step * index, height - 1 - (height - 3) * min(1.0, value / self.top))
        line = cr.copy_path()
        cr.line_to(width, height)
        cr.line_to(first, height)
        cr.close_path()
        cr.set_source_rgba(color.red, color.green, color.blue, 0.16)
        cr.fill()
        cr.append_path(line)
        cr.set_line_width(2)
        cr.set_source_rgba(color.red, color.green, color.blue, 1)
        cr.stroke()
        return False


class Dial(Gtk.Box):
    """Um cartão: o mostrador com a porcentagem, ao lado o nome, o destaque e o detalhe, e o gráfico; embaixo, os ícones."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.get_style_context().add_class("usage-card")
        self.arc, self.graph, self.heaviest = Arc(), History(), []
        self.value, self.name = _label("usage-percent", 0.5), _label("usage-name")
        self.value.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.highlight, self.detail = _label("usage-highlight"), _label("usage-detail")
        self.icons = Gtk.Box(spacing=8)
        for each in (self.graph, self.icons):
            each.set_no_show_all(True)
        face = Gtk.Overlay()
        face.set_valign(Gtk.Align.CENTER)
        face.add(self.arc)
        self.value.set_valign(Gtk.Align.CENTER)
        face.add_overlay(self.value)
        self.texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.texts.set_valign(Gtk.Align.CENTER)
        for each in (self.name, self.highlight, self.detail):
            self.texts.pack_start(each, False, False, 0)
        self.head = Gtk.Box(spacing=12)
        self.head.pack_start(face, False, False, 0)
        self.head.pack_start(self.texts, True, True, 0)
        self.body = Gtk.Box(spacing=8)
        self.body.pack_start(self.head, False, False, 0)
        self.body.pack_start(self.graph, True, True, 0)
        self.pack_start(self.body, False, False, 0)
        self.pack_start(self.icons, False, False, 0)

    def set_form(self, diameter, form, compact):
        self.arc.set_size_request(diameter, diameter)
        self.head.set_spacing(8 if compact else 12)
        for name, on in (("small", diameter < 100), ("smaller", diameter < 80)):
            _mark(self, name, on)
        beside = form == "list"                         # na lista, o cartão é largo e baixo
        self.body.set_orientation(Gtk.Orientation.HORIZONTAL if beside else Gtk.Orientation.VERTICAL)
        self.texts.set_size_request(112 if beside else -1, -1)
        self.graph.set_size_request(40, 26 if compact else 34 if form == "detailed" else 48)
        self.graph.set_visible(not compact or form == "simple")
        self.icons.set_visible(form == "detailed")
        self.icons.set_size_request(-1, 32)             # sem ícone ainda, o cartão já tem a altura que vai ter

    def show_data(self, name, percent, approximate, highlight, warmth, detail):
        self.name.set_text(name)
        self.value.set_text(percent_text(percent, approximate))
        self.highlight.set_text(highlight)
        self.detail.set_text(detail)
        self.arc.show_fraction((percent or 0) / 100)
        for each in (self.arc, self.graph):
            _mark(each, "high", percent is not None and percent >= HIGH)
        for each in ("warm", "hot"):
            _mark(self.highlight, each, each == warmth)


class Meter(Gtk.Box):
    """Uma medida de baixo: nome, valor e, se couber, a barra."""

    def __init__(self, name):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.get_style_context().add_class("usage-card")
        self.name, self.value, self.bar = _label("usage-name", text=name), _label("usage-value", 1.0), Gtk.ProgressBar()
        self.graph = History()
        self.value.set_ellipsize(Pango.EllipsizeMode.NONE)
        for each in (self.bar, self.graph):
            each.set_no_show_all(True)
        top = Gtk.Box(spacing=8)
        top.pack_start(self.name, True, True, 0)
        top.pack_start(self.value, False, False, 0)
        self.pack_start(top, False, False, 0)
        self.pack_start(self.bar, False, False, 0)
        self.pack_start(self.graph, True, True, 0)

    def show_data(self, value, percent):
        self.value.set_text(value)
        self.bar.set_visible(percent is not None)
        if percent is not None:
            self.bar.set_fraction(percent / 100)
            _mark(self.bar, "high", percent >= HIGH)

    def show_history(self, values):
        self.graph.set_size_request(-1, 9)
        self.graph.set_visible(True)
        self.graph.show_values(values, max(QUIET_NETWORK, *values))


class ProgramRow(Button):
    """Um programa aberto: ícone, nome, CPU, GPU e RAM; embaixo do nome, só quando há, o aviso do fechamento."""

    def __init__(self, name, on_click, columns):
        super().__init__(on_click=on_click, style="window-row", focusable=False)
        self.get_style_context().add_class("usage-row")
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.image = Gtk.Image()
        self.name, self.status = _label("window-title", text=name), _label("window-detail")
        self.status.set_no_show_all(True)
        self.percent, self.gpu, self.memory = (_label("usage-value", 1.0) for _each in range(3))
        self.gpu.set_no_show_all(True)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.set_valign(Gtk.Align.CENTER)
        texts.pack_start(self.name, False, False, 0)
        texts.pack_start(self.status, False, False, 0)
        content = Gtk.Box(spacing=8)
        content.pack_start(self.image, False, False, 0)
        content.pack_start(texts, True, True, 0)
        for label, width in zip((self.percent, self.gpu, self.memory), columns):
            label.set_size_request(width, -1)
            label.set_ellipsize(Pango.EllipsizeMode.NONE)
            content.pack_start(label, False, False, 0)
        self.add(content)

    def show_use(self, use, status="", with_gpu=False):
        self.gpu.set_visible(with_gpu)
        self.gpu.set_text(percent_text(use and use.gpu))
        self.percent.set_text(percent_text(use and use.percent))
        self.memory.set_text("—" if use is None or use.memory is None else size_text(use.memory))
        self.status.set_text(status)
        self.status.set_visible(bool(status))
        _mark(self, "warned", bool(status))


class ProgramList(Gtk.Box):
    """`on_choose(programa)` atende o clique numa linha; `on_close`, o do ✕."""

    def __init__(self, on_choose, on_close, compact=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.get_style_context().add_class("usage-list")
        self.set_size_request(COMPACT_LIST_WIDTH if compact else LIST_WIDTH, -1)
        self._on_choose, self._columns = on_choose, (38, 38, 66) if compact else (50, 50, 84)
        self.rows: dict[str, ProgramRow] = {}
        self.heads = {"percent": _label("usage-head", 1.0, _("CPU")), "gpu": _label("usage-head", 1.0, _("GPU")),
                      "memory": _label("usage-head", 1.0, _("RAM"))}
        self.heads["gpu"].set_no_show_all(True)
        self.close_button = Button("✕", lambda _button: on_close(), "usage-close", (40, 30) if compact else (44, 34), focusable=False)
        self.close_button.set_relief(Gtk.ReliefStyle.NONE)
        self.close_button.get_accessible().set_name(_("Close the list"))
        top = Gtk.Box(spacing=8)
        top.pack_start(_label("usage-title", text=_("Open programs")), True, True, 0)
        top.pack_start(self.close_button, False, False, 0)
        self.pack_start(top, False, False, 0)
        header = Gtk.Box(spacing=8)
        header.set_margin_end(10 if compact else 12)
        header.pack_start(Gtk.Box(), True, True, 0)
        for label, width in zip(self.heads.values(), self._columns):
            label.set_size_request(width, -1)
            header.pack_start(label, False, False, 0)
        self.pack_start(header, False, False, 0)
        self.empty = _label("empty-list", 0.5, _("No open programs"))
        self.empty.set_no_show_all(True)
        self.pack_start(self.empty, False, False, 40)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.add(self.box)
        self.pack_start(self.scroller, True, True, 0)

    def show_programs(self, programs, uses, statuses, set_icon, with_gpu=False):
        """`programs`: [(chave, nome, janela)], na ordem da tela. `set_icon(imagem, janela)` põe o ícone de uma linha nova."""
        keys = [key for key, _name, _window in programs]
        for key in [key for key in self.rows if key not in keys]:
            self.box.remove(self.rows.pop(key))
        for index, (key, name, window) in enumerate(programs):
            row = self.rows.get(key)
            if row is None:
                row = self.rows[key] = ProgramRow(name, lambda _row, chosen=key: self._on_choose(chosen), self._columns)
                set_icon(row.image, window)
                self.box.pack_start(row, False, False, 0)
                row.show_all()
            self.box.reorder_child(row, index)
            row.show_use(uses.get(key), statuses.get(key, ""), with_gpu)
        self.heads["gpu"].set_visible(with_gpu)
        self.empty.set_visible(not keys)
        self.scroller.set_visible(bool(keys))

    def mark(self, chosen, sorted_by, on_close=False):
        _mark(self.close_button, "selected", on_close)
        for key, row in self.rows.items():
            _mark(row, "selected", key == chosen)
        for field, label in self.heads.items():
            _mark(label, "sorted", field == sorted_by)
        self._scroll_to(chosen)
        GLib.idle_add(self._scroll_to, chosen)      # a linha recém-criada, ou que mudou de lugar, ainda não tem o novo

    def sees(self, key):
        """A linha está à vista? A que ainda não tem lugar conta como à vista."""
        row, scroll = self.rows.get(key), self.scroller.get_vadjustment()
        if row is None or row.get_allocated_height() <= 1:
            return True
        top = row.get_allocation().y - self.box.get_allocation().y
        return top < scroll.get_value() + scroll.get_page_size() and top + row.get_allocated_height() > scroll.get_value()

    def _scroll_to(self, key):
        row = self.rows.get(key)
        if row is not None and row.get_allocated_height() > 1:
            place = row.get_allocation()
            top = place.y - self.box.get_allocation().y
            self.scroller.get_vadjustment().clamp_page(top, top + place.height)
        return GLib.SOURCE_REMOVE


class UsageView(Gtk.Box):
    """`show_usage` atualiza os números no lugar. `form`: "simple", "detailed" ou "list", com a lista de programas ao lado."""

    def __init__(self, on_menu, on_choose, compact=False):
        super().__init__(spacing=12)
        self.compact, self.form, self.usage = compact, "simple", None
        self.get_style_context().add_class("usage")
        _mark(self, "compact", compact)
        self.dials: dict[str, Dial] = {}
        self.meters: dict[str, Meter] = {}
        self.history: dict[str, deque] = {}
        self.programs = ProgramList(on_choose, on_menu, compact)
        self.revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_RIGHT, transition_duration=160)
        self.revealer.add(self.programs)
        self.revealer.set_no_show_all(True)
        self.programs.show_all()
        self.waiting = _label("usage-detail", 0.5, _("Reading the system usage..."))
        gap = 6 if compact else 12
        self.dial_grid = Gtk.Grid(column_homogeneous=True, column_spacing=gap, row_spacing=gap)
        self.grid = Gtk.Grid(column_homogeneous=True, column_spacing=gap, row_spacing=gap)
        self.menu_button = Button("☰  " + _("Open programs"), lambda _button: on_menu(), "usage-menu", (-1, 30 if compact else 36),
                                  focusable=False)
        self.menu_button.set_relief(Gtk.ReliefStyle.NONE)
        self.menu_button.set_halign(Gtk.Align.START)
        self.menu_button.set_no_show_all(True)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)
        for each in (self.menu_button, self.waiting, self.dial_grid, self.grid):
            side.pack_start(each, False, False, 0)
        self.pack_start(self.revealer, False, False, 0)
        self.pack_start(side, True, True, 0)
        self.set_form("simple")

    def forget_history(self):
        """Ao voltar à aba, o gráfico recomeça: o tempo fora dela não foi medido."""
        self.history = {}

    def set_form(self, form):
        self.form = form
        listing = form == "list"
        self.grid.set_row_spacing(6 if self.compact or listing else 12)
        self.dial_grid.set_row_spacing(6 if self.compact or listing else 12)
        self.revealer.set_visible(listing)
        self.revealer.set_reveal_child(listing)
        self.menu_button.set_visible(not listing)
        self.grid.set_visible(not (listing and self.compact))       # ao lado da lista, na janela menor, só cabem os cartões
        self.grid.set_no_show_all(listing and self.compact)
        self._place(self.dial_grid, self.dials.values(), 1 if listing else 3)
        for dial in self.dials.values():
            self._shape(dial)
        self._rebuild_meters()
        if self.usage is not None:
            self.show_usage(self.usage, new=False)

    def _shape(self, dial):
        dial.set_form(DIAMETERS[self.compact, self.form], self.form, self.compact)

    @staticmethod
    def _place(grid, widgets, columns):
        for child in grid.get_children():
            grid.remove(child)
        for index, widget in enumerate(widgets):
            widget.set_hexpand(True)
            grid.attach(widget, index % columns, index // columns, 1, 1)

    def _rebuild_meters(self):
        self._place(self.grid, (), 1)
        self.meters = {}

    def _remember(self, key, value):
        self.history.setdefault(key, deque(maxlen=MOMENTS)).append(value or 0.0)

    def show_usage(self, usage, new=True):
        """`new`: é uma leitura nova, que entra nos gráficos, e não a mesma em outra forma."""
        self.usage = usage
        data = dials(usage)
        if [key for key, *_rest in data] != list(self.dials):
            self.dials = {key: Dial() for key, *_rest in data}
            self._place(self.dial_grid, self.dials.values(), 1 if self.form == "list" else 3)
            for dial in self.dials.values():
                dial.show_all()
                self._shape(dial)
        for key, *shown in data:
            if new:
                self._remember(key, shown[1])
            self.dials[key].show_data(*shown)
            self.dials[key].graph.show_values(self.history.get(key, ()))
        if new and usage.network is not None:
            self._remember("network", usage.network.incoming + usage.network.outgoing)
        below = meters(usage, self.form == "detailed")
        if [key for key, *_rest in below] != list(self.meters):
            self.meters = {key: Meter(name) for key, name, *_rest in below}
            columns = 1 if self.form == "list" else 3 if self.form == "detailed" and not self.compact else 2
            self._place(self.grid, self.meters.values(), columns)
            for meter in self.meters.values():
                meter.show_all()
        for key, _name, *shown in below:
            self.meters[key].show_data(*shown)
        if "network" in self.meters:
            self.meters["network"].show_history(self.history.get("network") or (0.0,))
        self.waiting.set_visible(not data and not below)

    def show_heaviest(self, windows_by_dial, set_icon):
        """`windows_by_dial`: {"cpu", "gpu" ou "memory": [janela de cada um dos programas mais pesados]}."""
        for key, windows in windows_by_dial.items():
            dial = self.dials.get(key)
            xids = [window.xid for window in windows[:HEAVIEST]]
            if dial is None or dial.heaviest == xids:
                continue
            dial.heaviest = xids
            for child in dial.icons.get_children():
                dial.icons.remove(child)
            for window in windows[:HEAVIEST]:
                image = Gtk.Image()
                set_icon(image, window)
                dial.icons.pack_start(image, False, False, 0)
                image.show()

    def mark_menu(self, on):
        _mark(self.menu_button, "selected", on)
