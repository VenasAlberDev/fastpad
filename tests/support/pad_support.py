"""Controle falso para os testes: um `InputDevice` sobre um pipe, sem tocar em /dev/input nem em uinput."""
import os
import threading
import types
from collections import deque
from unittest import mock

from evdev import AbsInfo, ecodes

PATH = "/dev/input/event-falso"
AXES = (ecodes.ABS_X, ecodes.ABS_Y, ecodes.ABS_RX, ecodes.ABS_RY)


class FakePad:
    """Abre como `evdev.InputDevice(path)`; `press`, `move` e `hat` fazem o papel do usuário."""
    name = "Controle falso"

    def __init__(self, path=PATH, axes=AXES, keys=(304, 305, 307, 308, 314, 315)):
        self.path = path
        self.keys = list(keys)
        self.values = {code: 0 for code in axes}
        self.calls = []                       # "grab", "ungrab" e "close", na ordem
        self.closed = False
        self.fd, self._write = os.pipe()
        self._queue = deque()
        self._lock = threading.Lock()

    # --- o que o código lê do evdev
    def absinfo(self, code):
        if self.closed or code not in self.values:
            raise OSError("eixo indisponível")
        return AbsInfo(self.values[code], -32768, 32767, 0, 0, 0)

    def capabilities(self, **_kwargs):
        return {ecodes.EV_KEY: self.keys, ecodes.EV_ABS: [(code, self.absinfo(code)) for code in self.values]}

    def read(self):
        with self._lock:
            if self.closed:
                raise OSError("controle fechado")
            os.read(self.fd, 4096)
            events = list(self._queue)
            self._queue.clear()
        return events

    def _control(self, name):
        if self.closed:
            raise OSError("controle fechado")
        self.calls.append(name)

    def grab(self):
        self._control("grab")

    def ungrab(self):
        self._control("ungrab")

    def close(self):
        with self._lock:
            if not self.closed:
                self.closed = True
                self.calls.append("close")
                os.close(self.fd)
                os.close(self._write)

    @property
    def grabbed(self):
        state = [name for name in self.calls if name in ("grab", "ungrab", "close")]
        return bool(state) and state[-1] == "grab"

    # --- o que o usuário faz
    def send(self, *events):
        with self._lock:
            for kind, code, value in events:
                if kind == ecodes.EV_ABS and code in self.values:
                    self.values[code] = value
                self._queue.append(types.SimpleNamespace(type=kind, code=code, value=value))
            os.write(self._write, b".")

    def press(self, code):
        self.send((ecodes.EV_KEY, code, 1), (ecodes.EV_KEY, code, 0))

    def move(self, code, value):
        self.send((ecodes.EV_ABS, code, value))

    hat = move


def make_reader(deliver=lambda _item: None, pad=None, **options):
    """Leitor de verdade sobre um controle falso, sem iniciar a thread. Devolve (leitor, controle)."""
    from devices.gamepad_reader import GamepadReader
    pad = pad or FakePad()
    with mock.patch("evdev.InputDevice", lambda _path: pad):
        return GamepadReader(pad.path, deliver, **options), pad


def translate(*events):
    """O que o leitor entrega à tela para estes eventos crus `(type, code, value)`."""
    items = []
    reader, _pad = make_reader(items.append)
    for latch in reader._latches.values():
        latch.rearm_seconds = latch.opposite_seconds = 0.0
    for kind, code, value in events:
        reader._translate(types.SimpleNamespace(type=kind, code=code, value=value))
    reader.stop()
    return items
