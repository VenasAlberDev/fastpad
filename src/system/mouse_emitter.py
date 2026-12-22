"""Movimento, botões e teclas sintéticos pela extensão XTEST do X11 (`libXtst`, por ctypes), e a rolagem suave por uma
roda virtual do kernel (`uinput`).

O ponteiro do XTEST não tem eixo de rolagem: por ele só saem cliques inteiros da roda. Uma roda virtual de alta
resolução rola aos poucos, como um touchpad. Sem acesso a `/dev/uinput`, valem os cliques."""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os

from evdev import UInput, ecodes

from i18n import _
from input.mouse import WheelClicks, WheelUnits

LOG = logging.getLogger("fastpad.mouse")

EVDEV_TO_X11 = 8            # no X11, o código da tecla é o do evdev mais 8


class SmoothWheel:
    """A roda virtual. Só ela é emitida; o movimento e o botão declarados fazem o sistema a tratar como um mouse."""
    EVERY = 2                   # um evento a cada tantos passos do ponteiro (4 ms): basta para 144 Hz

    def __init__(self):
        """OSError ou evdev.UInputError se não der para criar."""
        self._device = UInput({
            ecodes.EV_KEY: [ecodes.BTN_LEFT, ecodes.BTN_RIGHT, ecodes.BTN_MIDDLE],
            ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y, ecodes.REL_WHEEL, ecodes.REL_HWHEEL,
                            ecodes.REL_WHEEL_HI_RES, ecodes.REL_HWHEEL_HI_RES],
        }, name="FastPad scroll wheel", phys="fastpad/wheel")
        self._units = WheelUnits()
        self._turn = 0
        self._pending = [0, 0]
        self._notches = [0, 0]          # o que falta para o próximo passo inteiro, que o kernel também espera

    def scroll(self, x, y):
        moved = self._units.add(x, y)
        self._pending = [old + new for old, new in zip(self._pending, moved)]
        self._turn = (self._turn + 1) % self.EVERY
        if self._turn or not any(self._pending):
            return
        # No kernel, para cima é positivo; aqui, como na tela, para baixo é.
        axes = ((ecodes.REL_HWHEEL_HI_RES, ecodes.REL_HWHEEL, 1), (ecodes.REL_WHEEL_HI_RES, ecodes.REL_WHEEL, -1))
        for index, (fine, whole, sign) in enumerate(axes):
            units, self._pending[index] = self._pending[index], 0
            if not units:
                continue
            self._device.write(ecodes.EV_REL, fine, sign * units)
            total = self._notches[index] + units
            steps = int(total / WheelUnits.PER_STEP)
            self._notches[index] = total - steps * WheelUnits.PER_STEP
            if steps:
                self._device.write(ecodes.EV_REL, whole, sign * steps)
        self._device.syn()

    def close(self):
        self._device.close()


def open_smooth_wheel():
    """A roda virtual, ou None se este usuário não pode criá-la."""
    if os.environ.get("FASTPAD_NO_EVDEV_CAPTURE"):
        return None                 # testes automatizados: o dispositivo seria visto pelo sistema real
    try:
        return SmoothWheel()
    except Exception as exc:        # sem o módulo, sem permissão ou recusado pelo kernel
        LOG.info("No smooth scrolling (%s); using wheel clicks", exc)
        return None


class XTestEmitter:
    """Conexão própria com o servidor X, criada, usada e fechada por uma só thread (a do controle).

    Lembra o que está apertado: `release_all` e `close` nunca deixam botão ou tecla presos."""

    def __init__(self, display_name: str | None = None, make_wheel=open_smooth_wheel):
        names = [ctypes.util.find_library(name) for name in ("X11", "Xtst")]
        if not all(names):
            raise RuntimeError(_("The X.Org XTEST library (libxtst6) is not installed."))
        self._x11, self._xtst = (ctypes.CDLL(name) for name in names)
        self._bind()
        self._wheel, self._clicks = None, WheelClicks()
        self._held = []                     # ("button" ou "key", código), na ordem em que foram apertados
        self._display = self._x11.XOpenDisplay(display_name.encode() if display_name else None)
        if not self._display:
            raise RuntimeError(_("Could not open the X11 display."))
        ignored = [ctypes.byref(ctypes.c_int()) for _index in range(4)]
        if not self._xtst.XTestQueryExtension(self._display, *ignored):
            self.close()
            raise RuntimeError(_("The X11 display does not support XTEST."))
        self._wheel = make_wheel()

    def _bind(self):
        display, integer, unsigned, delay = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong
        for library, name, result, arguments in (
            (self._x11, "XOpenDisplay", display, [ctypes.c_char_p]),
            (self._x11, "XCloseDisplay", integer, [display]),
            (self._x11, "XFlush", integer, [display]),
            (self._xtst, "XTestQueryExtension", integer, [display] + [ctypes.POINTER(integer)] * 4),
            (self._xtst, "XTestFakeRelativeMotionEvent", integer, [display, integer, integer, delay]),
            (self._xtst, "XTestFakeButtonEvent", integer, [display, unsigned, integer, delay]),
            (self._xtst, "XTestFakeKeyEvent", integer, [display, unsigned, integer, delay]),
        ):
            function = getattr(library, name)
            function.restype, function.argtypes = result, arguments

    def move(self, dx, dy):
        if dx or dy:
            self._sent(self._xtst.XTestFakeRelativeMotionEvent(self._open(), dx, dy, 0))

    def button(self, code, pressed):
        self._set("button", code, pressed)

    def key(self, code, pressed):
        self._set("key", code, pressed)

    def click(self, code):
        self.button(code, True)
        self.button(code, False)

    def scroll(self, x, y):
        """Passos da roda (fração) na horizontal e na vertical; (0, 0) quando o analógico volta ao centro."""
        if self._wheel is not None:
            try:
                self._wheel.scroll(x, y)
                return
            except OSError as exc:
                LOG.warning("The virtual wheel failed (%s); using wheel clicks", exc)
                self._close_wheel()
        for button in self._clicks.add(x, y):
            self.click(button)

    def tap_keys(self, codes):
        """Aperta a combinação (códigos evdev) e a solta na ordem inversa."""
        try:
            for code in codes:
                self._set("key", code, True)
        finally:
            for code in reversed(codes):
                self._set("key", code, False)

    def release_all(self):
        for kind, code in reversed(self._held):
            self._fake(kind, code, False)
        self._held.clear()
        if self._display:
            self._x11.XFlush(self._display)

    def _close_wheel(self):
        wheel, self._wheel = self._wheel, None
        if wheel is not None:
            try:
                wheel.close()
            except OSError:
                pass

    def close(self):
        self._close_wheel()
        if self._display:
            self.release_all()
            self._x11.XCloseDisplay(self._display)
            self._display = None

    def _open(self):
        if not self._display:
            raise RuntimeError("mouse emitter already closed")
        return self._display

    def _set(self, kind, code, pressed):
        self._open()
        if pressed == ((kind, code) in self._held):
            return
        if pressed:
            self._held.append((kind, code))
        else:
            self._held.remove((kind, code))
        self._sent(self._fake(kind, code, pressed))

    def _fake(self, kind, code, pressed):
        if kind == "key":
            return self._xtst.XTestFakeKeyEvent(self._display, code + EVDEV_TO_X11, int(pressed), 0)
        return self._xtst.XTestFakeButtonEvent(self._display, code, int(pressed), 0)

    def _sent(self, accepted):
        if not accepted:
            raise RuntimeError(_("The X11 server refused a mouse event."))
        self._x11.XFlush(self._display)
