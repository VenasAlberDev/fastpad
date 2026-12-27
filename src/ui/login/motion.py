"""Animações das telas de login e bloqueio, no ritmo do monitor. Com elas desligadas no sistema, tudo muda de uma vez."""
from __future__ import annotations

import cairo

from ..gtk import Gtk

LONGEST_STEP = 1 / 30           # segundos: um quadro demorado atrasa a animação, em vez de fazê-la saltar


def enabled(widget) -> bool:
    return widget.get_mapped() and widget.get_settings().get_property("gtk-enable-animations")


def soft(part):
    """Sai e chega devagar."""
    return part * part * (3 - 2 * part)


class Ticker:
    """`step(segundos)` a cada quadro, enquanto devolver True. Segura o relógio da janela, em vez de usar o
    `add_tick_callback`: o bloqueio original destrói a nossa janela por fora, e o GTK se perde com uma animação no meio."""

    def __init__(self, step):
        self.step, self.clock, self.handler = step, None, 0

    @property
    def running(self) -> bool:
        return self.clock is not None

    def start(self, widget):
        if not self.running:
            self.clock = widget.get_frame_clock()
            self.handler = self.clock.connect("update", self._update)
            self.clock.begin_updating()

    def stop(self):
        if self.running:
            clock, self.clock = self.clock, None
            if clock.handler_is_connected(self.handler):        # a janela pode já ter levado o relógio
                clock.disconnect(self.handler)
            clock.end_updating()

    def _update(self, clock):
        if not self.step(clock.get_frame_time() / 1e6):
            self.stop()


class Motion:
    """Um valor de 0 a 1: `show(valor)` a cada quadro, até chegar ao pedido em `go`."""

    def __init__(self, widget: Gtk.Widget, seconds, show):
        self.widget, self.seconds, self.show = widget, seconds, show
        self.value = self.start = self.target = 0.0
        self.passed, self.last, self.ticker = 0.0, None, Ticker(self._tick)

    @property
    def running(self) -> bool:
        return self.ticker.running

    def go(self, target, start=None):
        """`start`: recomeça dali, mesmo que já esteja no pedido."""
        if start is not None:
            self.value = start
        if target != self.target or start is not None:
            self.start, self.target, self.passed = self.value, target, 0.0
        if self.value == target or not enabled(self.widget):
            self.ticker.stop()
            self._set(target)
        elif not self.running:
            self.last = None
            self.ticker.start(self.widget)
            self._set(self.value)

    def _tick(self, now):
        self.passed += 0 if self.last is None else min(now - self.last, LONGEST_STEP)
        self.last = now
        part = min(1, self.passed / self.seconds)
        if part == 1:
            self.ticker.stop()
        self._set(self.target if part == 1 else self.start + (self.target - self.start) * soft(part))
        return part < 1

    def _set(self, value):
        self.value = value
        self.show(value)


class Pictures:
    """Imagens das partes de uma tela, para movê-las sem refazer letras, bordas e sombras a cada quadro.

    Enquanto `moving`, as partes continuam no lugar e atendem ao mouse, mas quem as desenha é `paint`."""

    def __init__(self, screen, parts, margin):
        """`parts`: nome -> widget; um que está dentro de outro tem a própria imagem e não sai na do outro."""
        self.screen, self.parts, self.margin = screen, parts, margin     # `margin`: a sombra passa do tamanho da parte
        self.taken, self.taking, self.moving = {}, None, False
        for part in parts.values():
            part.connect("draw", self._hidden)

    def _hidden(self, part, _context):
        return self.moving if self.taking is None else part is not self.taking

    def set_moving(self, moving):
        if moving != self.moving:
            self.moving = moving
            self.taken = {}
            self.screen.queue_draw()

    def forget(self):
        """O que as partes mostram mudou."""
        self.taken = {}

    def paint(self, context, name, across=0.0, down=0.0, alpha=1.0):
        part = self.parts[name]
        if not part.get_mapped() or alpha <= 0:
            return
        if name not in self.taken:
            self.taken[name] = self._take(part)
        picture, x, y = self.taken[name]
        context.set_source_surface(picture, x + across, y + down)
        context.paint_with_alpha(alpha)

    def _take(self, part):
        x, y = part.translate_coordinates(self.screen, 0, 0)
        self.taking = part
        try:
            return picture_of(part, self.margin), x - self.margin, y - self.margin
        finally:
            self.taking = None


class Frames:
    """O fundo, a borda e a sombra de widgets de um mesmo feitio, cada aparência desenhada pelo GTK uma vez só. A sombra é quase
    todo o custo de um quadro, e o widget é refeito sempre que algo muda perto dele. O que está dentro vai por cima, na hora.

    `classes`: as da folha que mudam a moldura. `margin`: quanto a sombra passa do tamanho do widget."""

    def __init__(self, margin, classes):
        self.margin, self.classes, self.kept = margin, classes, {}

    def dress(self, widget):
        widget.connect("draw", self._draw)

    def _draw(self, widget, context):
        style = widget.get_style_context()
        size = widget.get_allocated_width(), widget.get_allocated_height()
        look = (*size, int(widget.get_state_flags()), *(style.has_class(name) for name in self.classes))
        if look not in self.kept:
            picture = self.kept[look] = similar(widget, *(side + 2 * self.margin for side in size))
            inside = cairo.Context(picture)
            Gtk.render_background(style, inside, self.margin, self.margin, *size)
            Gtk.render_frame(style, inside, self.margin, self.margin, *size)
        context.set_source_surface(self.kept[look], -self.margin, -self.margin)
        context.paint()
        for child in widget.get_children():
            widget.propagate_draw(child, context)
        return True


def picture_of(widget, margin):
    """O widget como está na tela, com `margin` em volta para a sombra."""
    picture = similar(widget, *(size + 2 * margin for size in (widget.get_allocated_width(), widget.get_allocated_height())))
    context = cairo.Context(picture)
    context.translate(margin, margin)
    widget.draw(context)
    return picture


def similar(widget, width, height, opaque=False):
    """Uma imagem guardada junto da tela, no servidor gráfico: copiá-la não passa de novo pelo processador."""
    content = cairo.Content.COLOR if opaque else cairo.Content.COLOR_ALPHA
    return widget.get_window().create_similar_surface(content, width, height)
