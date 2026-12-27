"""O que está escrito no campo da senha: uma bolinha por caractere, ou o texto quando a pessoa o mostra, e o cursor no fim."""
from __future__ import annotations

import math

from ..common import timers
from ..gtk import GLib, Gtk, PangoCairo
from . import motion

MASK = "●"
RADIUS, STEP, HEIGHT = 7, 24, 40                    # medidas do desenho, em 1920x1080
CARET_WIDTH, CARET_HEIGHT, CARET_GAP = 3, 32, 5
CARET_COLOR, ERROR_COLOR = (0x6F / 255, 0xE0 / 255, 0x8A / 255), (0xFF / 255, 0x8A / 255, 0x8F / 255)
APPEAR, VANISH, FOLLOW = 0.11, 0.09, 0.025          # segundos; o último: quanto o cursor demora para acompanhar
CHECKING, CHECKING_AFTER = 3, 0.12                  # bolinhas da conferência; segundos: uma resposta imediata não as mostra
BLINK, BLINKS = 530, 20                             # ms; depois disso sem uso o cursor fica parado, aceso


def _pop(part):
    """Cresce, passa um pouco do tamanho e volta."""
    return 1 + 2.7 * (part - 1) ** 3 + 1.7 * (part - 1) ** 2


class TypedView(Gtk.DrawingArea):
    def __init__(self, scale):
        super().__init__(hexpand=True)
        self.scale = scale
        self.set_size_request(1, scale(HEIGHT))
        self.get_style_context().add_class("typed")
        self.count, self.revealed, self.busy, self.failed = 0, None, False, False
        self.born, self.dying = [], []              # quando cada bolinha apareceu; (posição, quando saiu)
        self.busy_since = 0.0
        self.end = 0.0                              # onde o cursor está; anda até o fim do que foi escrito
        self.last = None
        self.ticker = motion.Ticker(self._tick)
        self.lit, self.blinks, self.blinker = True, 0, None
        self.connect("draw", lambda _view, context: self.paint(context))
        self.connect("map", lambda _view: self._wake())
        self.connect("unmap", lambda _view: self._rest())
        self.connect("destroy", lambda _view: (self._rest(), self.ticker.stop()))

    def get_text(self):
        return MASK * self.count if self.revealed is None else self.revealed

    def show_typed(self, count, revealed=None, busy=False, failed=False):
        if (count, revealed, busy, failed) == (self.count, self.revealed, self.busy, self.failed):
            return
        moving = motion.enabled(self) and revealed is None and self.revealed is None
        now = GLib.get_monotonic_time() / 1e6
        if moving:
            self.dying += [(index, now) for index in range(count, self.count)]
            self.born = self.born[:count] + [now] * (count - self.count)
        else:
            self.born, self.dying = [0.0] * count, []
        if busy and not self.busy:
            self.busy_since = now
        self.count, self.revealed, self.busy, self.failed = count, revealed, busy, failed
        if moving or busy and motion.enabled(self):
            if not self.ticking:
                self.last = None
                self.ticker.start(self)
        else:
            self.end = self._target()
        self._wake()
        self.queue_draw()

    # --- cursor ----------------------------------------------------------------------------------------------------
    def _wake(self):
        """Quem digita vê o cursor aceso; ele volta a piscar em seguida."""
        self._rest()
        self.lit, self.blinks = True, 0
        if self.get_mapped():
            self.blinker = GLib.timeout_add(BLINK, self._blink)

    def _rest(self):
        self.blinker = timers.cancel(self.blinker)

    def _blink(self):
        self.lit, self.blinks = not self.lit, self.blinks + 1
        self.queue_draw()
        if self.blinks < BLINKS:
            return True
        self.blinker = None
        return False

    # --- desenho ---------------------------------------------------------------------------------------------------
    def _layout(self):
        return self.create_pango_layout(self.revealed)

    def _target(self):
        if self.revealed is not None:
            return self._layout().get_pixel_size()[0]
        return self.count * STEP * self.scale.factor

    @property
    def ticking(self) -> bool:
        return self.ticker.running

    def _tick(self, now):
        target = self._target()
        passed = 0 if self.last is None else now - self.last
        self.last = now
        self.end = target - (target - self.end) * math.exp(-passed / FOLLOW)
        self.dying = [(index, left) for index, left in self.dying if now - left < VANISH]
        moving = bool(self.busy or self.dying or abs(target - self.end) > 0.3 or (self.born and now - self.born[-1] < APPEAR))
        if not moving:
            self.end = target
        self.queue_draw()
        return moving

    def paint(self, context):
        size, height = self.scale.factor, self.get_allocated_height()
        width, middle = self.get_allocated_width(), height / 2
        room = (CARET_GAP * 2 + CARET_WIDTH) * size
        context.rectangle(0, 0, width, height)
        context.clip()
        context.translate(min(0, width - room - self.end), 0)       # a senha comprida mostra o fim, onde se digita
        color = self.get_style_context().get_color(self.get_state_flags())
        context.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        if self.revealed is not None:
            layout = self._layout()
            context.move_to(0, middle - layout.get_pixel_size()[1] / 2)
            PangoCairo.show_layout(context, layout)
        else:
            now = GLib.get_monotonic_time() / 1e6
            dots = [(index, _pop(min(1, max(0, now - born) / APPEAR))) for index, born in enumerate(self.born)]
            dots += [(index, 1 - min(1, (now - left) / VANISH)) for index, left in self.dying]
            for index, part in dots:
                context.arc((index + 0.5) * STEP * size, middle, max(0, RADIUS * size * part), 0, 2 * math.pi)
                context.fill()
            if self.busy and not dots:
                self._paint_checking(context, now - self.busy_since - CHECKING_AFTER, middle)
        if self.lit and not self.busy:
            context.set_source_rgb(*(ERROR_COLOR if self.failed else CARET_COLOR))
            context.rectangle(round(self.end + CARET_GAP * size), middle - CARET_HEIGHT * size / 2,
                              max(1, round(CARET_WIDTH * size)), CARET_HEIGHT * size)
            context.fill()
        return False

    def _paint_checking(self, context, passed, middle):
        """Conferindo: o sistema demora uns 2 segundos para recusar uma senha, de propósito, e a tela não pode parecer parada."""
        if not self.ticking:
            passed = 1.0                    # sem animações: paradas, desde o começo
        if passed <= 0:
            return
        size, color = self.scale.factor, self.get_style_context().get_color(self.get_state_flags())
        for index in range(CHECKING):
            wave = (1 + math.sin(2 * math.pi * (passed * 1.1 - index * 0.17))) / 2 if self.ticking else 0.5
            context.set_source_rgba(color.red, color.green, color.blue, min(1, passed / 0.2) * (0.25 + 0.65 * wave))
            context.arc((index + 0.5) * STEP * size, middle, RADIUS * size * (0.6 + 0.4 * wave), 0, 2 * math.pi)
            context.fill()
