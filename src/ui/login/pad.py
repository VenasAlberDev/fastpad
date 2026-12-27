"""O controle nas telas de login e bloqueio: cada entrada vira um gesto na tela, com os botões de `input/password_keys.py`."""
from __future__ import annotations

import threading

from devices import hotplug, identity
from devices.gamepad_group import GamepadGroup
from devices.gamepad_reader import EV_KEY, HAT_AXES
from input.buttons import POSITIONAL_DRIVERS
from input.gamepad import leading_axis
from input.password_keys import BUTTONS, ERASE
from ..common import timers
from ..gtk import GLib

CODES = {304: "south", 305: "east", 308: "north", 310: "left_shoulder", 311: "right_shoulder", 315: "start"}
DPAD = {544: "up", 545: "down", 546: "left", 547: "right"}
REPEAT_AFTER, REPEAT_EVERY = 400, 110           # ms: andar e apagar se repetem com o botão mantido


class ScreenPad:
    """Todos os controles conectados, na `screen` (`LoginScreen`). Só vale o que chega com a captura (`set_grabbed`)."""

    def __init__(self, screen, on_connected=None, on_used=None):
        """`on_connected(família)`: há um controle, mesmo que ninguém o tenha usado ainda; `on_used()`: usaram, antes da ação."""
        self.on_used = on_used or (lambda: None)
        self.screen, self.source, self.held = screen, None, None
        self.group = GamepadGroup(self.receive, self._soon, on_lost=lambda *_lost: self.release(),
                                  on_found=lambda: on_connected(self.family()) if on_connected else None)
        self.watcher = None

    @staticmethod
    def _soon(function, *values):
        """Antes dos temporizadores que já venceram: senão, com a tela ocupada, a repetição anda depois de soltarem o botão."""
        GLib.idle_add(function, *values, priority=GLib.PRIORITY_HIGH)

    def start(self):
        self.watcher = hotplug.HotplugWatcher(on_change=self.scan, call_soon=GLib.idle_add,
                                              set_timer=GLib.timeout_add, cancel_timer=timers.cancel)
        self.watcher.start()
        self.scan()

    def scan(self, _reason=None):
        """Fora da thread da tela: abrir os dispositivos pode demorar."""
        threading.Thread(target=lambda: GLib.idle_add(self.group.adopt, identity.scan_connected_gamepads()),
                         name="gamepad-scan", daemon=True).start()

    def set_grabbed(self, enabled):
        if not enabled:
            self.release()
        self.group.set_grabbed(enabled)

    def stop(self):
        self.release()
        if self.watcher is not None:
            self.watcher.stop()
        self.group.stop()

    def receive(self, event):
        if not self.group.accept(event):
            return
        if event.type == EV_KEY:
            if event.code in DPAD:
                self._direction(("button", event.code), DPAD[event.code] if event.value else "", event.value)
            elif event.value == 1 and event.code in CODES:
                self._press(BUTTONS[CODES[event.code]], event)
            elif event.value == 0 and self.held == ("button", event.code):
                self.release()
        elif event.code in HAT_AXES:
            self._direction(("hat", event.code), self._name(event.code % 2 == 0, event.value), 1)
        elif event.transition is not None and (
                not event.transition or leading_axis(event.code, {**self.group.axis_values(), event.code: event.normalized})):
            self._direction(("stick", event.code), self._name(event.code in (0, 3), event.transition), 1)

    @staticmethod
    def _name(horizontal, value):
        return (("left", "right") if horizontal else ("up", "down"))[value > 0] if value else ""

    def _direction(self, source, direction, value):
        if value == 2:
            return                                          # a repetição é a daqui, igual em todo controle
        if direction:
            self._used()
            self._hold(source, lambda: self.screen.move(direction))
        elif self.held == source:
            self.release()

    def _press(self, action, event):
        self.release()                                      # a direção ainda segura não anda depois de a tecla ser escolhida
        self._used()
        screen = self.screen
        if action == "erase":
            if screen.state.choices:
                screen.on_action("close", None)             # numa lista, não há o que apagar: volta
            else:
                self._hold(("button", event.code), lambda: screen.press_key(ERASE))
        elif action == "select":
            screen.select()
        elif screen.state.choices:
            return
        elif action == "page":
            screen.next_page()
        elif action == "reveal":
            screen.reveal()
        else:
            screen.press_key(action)                        # "shift" e "enter": o botão soa como a tecla que ele substitui

    def family(self):
        """Os desenhos dos botões do controle em uso."""
        return "playstation" if identity.input_driver(self.group.active or "") in POSITIONAL_DRIVERS else "xbox"

    def _used(self):
        self.on_used()
        family = self.family()
        if self.screen.state.family != family:
            self.screen.update(family=family)

    def _hold(self, source, act):
        self.release()
        self.held = source
        act()

        def again():
            act()
            self.source = GLib.timeout_add(REPEAT_EVERY, repeat)
            return False

        def repeat():
            act()
            return True
        self.source = GLib.timeout_add(REPEAT_AFTER, again)

    def release(self):
        self.held = None
        timers.cancel(self.source)
        self.source = None
