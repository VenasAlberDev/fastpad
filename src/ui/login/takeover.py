"""A nossa tela de login no lugar da original do sistema, quando apertam um botão do controle.

O LightDM conversa com uma tela por vez, e não há compositor para uma janela transparente. Por isso a original é fotografada
e coberta pela própria foto (`Curtain`), fechada por trás dela, e só então a nossa abre, na mesma janela, e a foto se apaga.
Na volta (`Return`), é a nossa imagem que se apaga sobre a original, depois de ela se desenhar por baixo.
"""
from __future__ import annotations

import logging
import os
import signal
import sys
import time

import cairo

from devices.gamepad_reader import EV_KEY, HAT_AXES
from system.lock_stage import KeepHidden, LockStage
from ..gtk import Gdk, GLib, Gtk
from .motion import Motion, picture_of, similar
from .pad import ScreenPad
from .session import Session

LOG = logging.getLogger("fastpad.login")
FADE_SECONDS = 0.35
CLOSING_SECONDS = 1.5           # quanto a original tem para fechar sozinha
LOOK_EVERY = 50                 # ms: a original está pronta?
STILL_SECONDS = 0.25            # sem mudar por esse tempo, ela acabou de se desenhar
OPENING_SECONDS = 6.0           # quanto ela tem para isso; depois, aparece como estiver
SAMPLE = 64, 36                 # o tamanho da miniatura comparada


def main_monitor(display):
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    return monitor.get_geometry(), monitor.get_scale_factor()


def screen_picture():
    """Tudo o que está nos monitores agora, guardado no servidor gráfico."""
    root = Gdk.get_default_root_window()
    picture = root.create_similar_surface(cairo.Content.COLOR, root.get_width(), root.get_height())
    context = cairo.Context(picture)
    Gdk.cairo_set_source_window(context, root, 0, 0)
    context.paint()
    return picture


def leave_behind(picture=None):
    """O que aparece onde não há janela, mesmo depois de este programa sair; sem `picture`, preto."""
    pattern = cairo.SurfacePattern(picture) if picture else cairo.SolidPattern(0, 0, 0)
    if picture:
        pattern.set_extend(cairo.Extend.REPEAT)
    Gdk.get_default_root_window().set_background_pattern(pattern)
    Gdk.flush()


class Curtain:
    """A foto da tela por cima dela mesma: ninguém vê o que muda por trás. `lift(tela)` a apaga aos poucos sobre a tela
    já posta em `window`; `reveal(imagem, então)`, sobre uma imagem, e avisa no fim."""

    def __init__(self, inside=None):
        """`inside`: a janela do servidor gráfico em que ela fica; quem a cria a põe à vista."""
        self.area, _density = main_monitor(Gdk.Display.get_default())
        self.before, self.after, self.screen, self.then = screen_picture(), None, None, None
        leave_behind(self.before)               # os outros monitores continuam como estão quando a original fechar
        self.window = Gtk.Plug.new(inside) if inside else Gtk.Window(type=Gtk.WindowType.TOPLEVEL, decorated=False, title="FastPad")
        self.window.connect("draw", self._draw)
        self.window.set_default_size(self.area.width, self.area.height)
        self.window.move(self.area.x, self.area.y)
        self.window.realize()
        self.window.get_window().set_background_pattern(None)       # sem isso, um quadro preto antes do primeiro desenho
        self.fade = Motion(self.window, FADE_SECONDS, self._step)
        self.window.show()

    def lift(self, screen):
        self.screen = screen
        self.fade.go(1.0)

    def reveal(self, picture, then):
        self.after, self.then = picture, then
        self.fade.go(1.0)

    def _step(self, value):
        if value >= 1 and self.then is not None:
            self.then()                         # a janela sai com o último quadro ainda nela
            return
        if value >= 1:
            self.before = self.after = None
        self.window.queue_draw()

    def _draw(self, _window, context):
        if self.before is None:
            return False
        if self.screen is not None and self.after is None:
            self.after = picture_of(self.screen, 0)
        if self.after is not None:
            context.set_source_surface(self.after, 0, 0)
            context.paint()
        context.set_source_surface(self.before, -self.area.x, -self.area.y)
        context.paint_with_alpha(1 - self.fade.value)
        return True


class WakePad(ScreenPad):
    """Só espera um botão ou o direcional; o analógico, não, porque um gasto se mexe sozinho."""

    def __init__(self, on_press):
        super().__init__(None, on_used=on_press)

    def receive(self, event):
        if self.group.accept(event) and (event.type == EV_KEY and event.value == 1
                                         or event.code in HAT_AXES and event.value):
            self.on_used()


class Return:
    """A volta à tela do sistema: a nossa imagem, que ficou no fundo, continua por cima até a original se desenhar, e se apaga
    sobre ela. `then()` é chamado no fim, sempre; se algo falhar, a original aparece de uma vez."""

    def __init__(self, then):
        self.then, self.curtain, self.hidden = then, None, None
        self.sample, self.still, self.began = None, 0.0, time.monotonic()

    def start(self):
        area, _density = main_monitor(Gdk.Display.get_default())
        self.area = area.x, area.y, area.width, area.height
        try:
            self.stage = LockStage()
            if self.stage.behind(None, *self.area) is not None:
                LOG.info("The original login screen came first: no transition")
                self._end()
                return
            self.hidden = KeepHidden()              # antes de a original abrir: o que ela desenhar coberta já é guardado
            self.curtain = Curtain(self.hidden.top)
            ours = self.curtain.window.get_window()
            ours.move(*self.area[:2])
            Gdk.flush()
            self.stage.show(ours.get_xid())
        except (OSError, RuntimeError) as exc:
            LOG.warning("No transition to the original login screen: %s", exc)
            self._end()
            return
        GLib.timeout_add(LOOK_EVERY, self._look)

    def _look(self):
        now = time.monotonic()
        late = now - self.began > OPENING_SECONDS
        try:
            window = self.stage.behind(self.hidden.top, *self.area)
            picture = self._picture(window, self.area[2], self.area[3]) if window is not None else None
            sample = self._sample(picture) if picture is not None else None
        except RuntimeError as exc:
            LOG.warning("No transition to the original login screen: %s", exc)
            self._end()
            return False
        if sample is None or sample != self.sample:
            self.sample, self.still = sample, now
        if picture is not None and (late or now - self.still >= STILL_SECONDS):
            LOG.info("The original login screen is ready after %.2f s", now - self.began)
            self.curtain.reveal(picture, self._end)
            return False
        if late:
            self._end()
        return not late

    def _picture(self, window, width, height):
        """O que a janela desenhou, copiado dentro do servidor gráfico; None se ela já saiu."""
        from gi.repository import GdkX11
        display = Gdk.Display.get_default()
        Gdk.error_trap_push()
        source = GdkX11.X11Window.foreign_new_for_display(display, window)
        picture = None
        if source is not None:
            _origin, x, y = source.get_origin()
            picture = similar(self.curtain.window, width, height, opaque=True)
            context = cairo.Context(picture)
            Gdk.cairo_set_source_window(context, source, x - self.area[0], y - self.area[1])
            context.paint()
            picture.flush()
        return None if Gdk.error_trap_pop() else picture

    def _sample(self, picture):
        small = cairo.ImageSurface(cairo.Format.RGB24, *SAMPLE)
        near = similar(self.curtain.window, *SAMPLE, opaque=True)
        context = cairo.Context(near)
        context.scale(SAMPLE[0] / self.area[2], SAMPLE[1] / self.area[3])
        context.set_source_surface(picture, 0, 0)
        context.paint()
        copy = cairo.Context(small)
        copy.set_source_surface(near, 0, 0)
        copy.paint()
        small.flush()
        return bytes(small.get_data())

    def _end(self):
        if self.curtain is not None:
            self.curtain.window.destroy()
            Gdk.flush()
        if self.hidden is not None:
            self.hidden.close()
        self.then()


class Takeover:
    """`original`: o processo da tela do sistema; `on_taken()` é chamado antes de fechá-la. `back`: ela abre de volta, com a nossa
    imagem ainda na tela."""

    def __init__(self, original, on_taken, back=False):
        self.original, self.on_taken, self.back = original, on_taken, back
        self.curtain = self.error = None
        self.family = ""
        self.pad = WakePad(self._pressed)
        self.session = Session(self.pad.set_grabbed)        # com outra pessoa à frente ("Trocar usuário"), o botão é dela

    def run(self):
        """Espera o botão e fecha a original. Um erro sai daqui como exceção; antes de `on_taken`, a original continua."""
        sys.excepthook = self._broken
        Return(self._wait).start() if self.back else self._wait()
        Gtk.main()
        sys.excepthook = sys.__excepthook__
        self.pad.stop()
        if self.error is not None:
            raise self.error
        return self

    def _wait(self):
        # Depois de "Tela do sistema", o fundo ainda é a nossa imagem, e apareceria quando a original fechasse ao entrar. O que já
        # está à vista não muda: o servidor gráfico só pinta o fundo onde uma janela sai.
        leave_behind()
        self.pad.start()
        self.pad.set_grabbed(self.session.active)
        LOG.info("Waiting for a controller button")

    def _broken(self, _kind, error, _trace):
        self.error = error
        Gtk.main_quit()

    def _pressed(self):
        if self.curtain is not None:
            return
        LOG.info("Controller button: opening the FastPad login screen")
        self.family = self.pad.family()
        self.curtain = Curtain()
        GLib.idle_add(self._close_original)         # depois do primeiro desenho da cortina

    def _close_original(self):
        self.on_taken()
        self.asked = time.monotonic()
        self._signal(signal.SIGTERM)
        GLib.timeout_add(15, self._closed)
        return False

    def _signal(self, number):
        """False se ela já saiu."""
        try:
            os.kill(self.original, number)
            return True
        except ProcessLookupError:
            return False

    def _closed(self):
        late = time.monotonic() - self.asked > CLOSING_SECONDS
        if self._signal(signal.SIGKILL if late else 0):
            return True
        LOG.info("The original login screen closed in %.2f s", time.monotonic() - self.asked)
        Gtk.main_quit()
        return False
