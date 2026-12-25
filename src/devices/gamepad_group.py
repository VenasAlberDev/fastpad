"""Todos os controles conectados, lidos como um só. O mesmo no Launcher e no configurador.

Cada controle tem o seu `GamepadReader`. Com a tela em foco todos ficam capturados, e vale um por vez: o que está em
uso (`active`). Outro assume ao ser usado de verdade, quando o atual está solto e quieto há um instante. Sem essa
espera, um controle virtual que espelha o físico (Steam Input) repetiria cada toque.

Quem usa avisa quais controles estão conectados (`adopt`) e pergunta a cada entrada se ela vale (`accept`). Fora a
leitura, tudo roda na thread principal; `call_soon` é o caminho até ela (`GLib.idle_add`).
"""
from __future__ import annotations

import logging
import os

from .gamepad_reader import EV_KEY, HAT_AXES, STICK_RELEASE, GamepadReader

LOG = logging.getLogger("fastpad.pad")

TAKEOVER_SECONDS = 0.25         # silêncio do controle em uso antes de outro poder assumir


def _deliberate(event) -> bool:
    """Botão apertado, direcional fora do centro ou direção do analógico recém-aceita."""
    if event.type == EV_KEY:
        return event.value == 1
    return bool(event.value if event.code in HAT_AXES else event.transition)


class GamepadGroup:
    def __init__(self, deliver, call_soon, on_lost=None, on_found=None, on_grabbed=None, triggers=False):
        """`deliver(entrada)` recebe `PadInput` com o `path` de origem, na thread principal. `on_lost(path, exc)`: um
        controle parou de responder; `on_found()`: outro passou a ser lido; `on_grabbed()`: um controle que outro
        programa segurava foi capturado depois de `set_grabbed` ter voltado. `triggers`: ver `GamepadReader`."""
        self._triggers = triggers
        self._deliver = deliver
        self._call_soon = call_soon
        self._on_lost = on_lost
        self._on_found = on_found
        self._on_grabbed = on_grabbed
        self._readers = {}              # nó -> GamepadReader
        self._identities = {}           # nó -> identificador do controle
        self._wanted = False            # a tela quer a captura: vale também para quem chegar depois
        self._stopped = False
        self.active = None
        self._held = set()              # botões que o controle em uso mantém apertados
        self._last_use = float("-inf")

    @property
    def name(self):
        reader = self._readers.get(self.active)
        return reader.name if reader is not None else None

    @property
    def grabbed(self) -> bool:
        return any(reader.grabbed for reader in self._readers.values())

    def identity(self, path) -> str:
        return self._identities.get(path, "")

    def has_axis(self, code) -> bool:
        return any(reader.has_axis(code) for reader in self._readers.values())

    def axis_values(self) -> dict:
        """Posição atual dos analógicos do controle em uso."""
        reader = self._readers.get(self.active)
        return reader.axis_values() if reader is not None else {}

    def open(self, path, identity=""):
        """Passa a ler o controle (OSError se não der). O primeiro aberto é o que está em uso."""
        reader = GamepadReader(
            path, deliver=lambda event: self._call_soon(self._deliver, event._replace(path=path)),
            on_error=lambda exc: self._call_soon(self._lost, path, reader, exc),
            on_late_grab=lambda: self._call_soon(self._grabbed_late), triggers=self._triggers)
        if self._wanted:
            reader.set_grabbed(True)
        self._readers[path] = reader
        self._identities[path] = identity
        if self.active is None:
            self._activate(path)
        reader.start()

    def adopt(self, connected):
        """Passa a ler os controles de `connected` (de `scan_connected_gamepads`) que ainda não são lidos.

        Nenhum sai por não estar na lista: quem sai é o que parou de responder."""
        if self._stopped or os.environ.get("FASTPAD_NO_EVDEV_CAPTURE"):     # testes: nunca um controle real
            return
        found = False
        for item in connected:
            for path in item.get("nodes", ()):
                if path in self._readers:
                    self._identities[path] = item["id"]
                    continue
                try:
                    self.open(path, item["id"])
                    found = True
                except OSError as exc:
                    LOG.warning("Could not read the controller %s: %s", path, exc)
        if found and self._on_found is not None:
            self._on_found()

    def set_grabbed(self, enabled) -> bool:
        """Pede ou solta a captura de todos; devolve se algum ficou capturado."""
        self._wanted = bool(enabled) and not self._stopped
        if not self._wanted:
            self._held.clear()          # sem a captura, o aviso de que o botão foi solto não chega
        for reader in self._readers.values():
            reader.set_grabbed(self._wanted)
        return self.grabbed

    def stop(self):
        self._stopped = True
        self._wanted = False
        for reader in self._readers.values():
            reader.stop()
        self._readers.clear()

    def accept(self, event) -> bool:
        """A entrada vale? Se vier de outro controle e ele puder assumir, passa a ser o controle em uso."""
        if event.path not in self._readers:
            return False                # chegou atrasada, de um controle que já saiu
        if event.path != self.active:
            quiet = not self._held and event.time - self._last_use >= TAKEOVER_SECONDS
            if not _deliberate(event) or not (quiet or self.active is None):
                return False
            self._activate(event.path)
        if event.type == EV_KEY:
            (self._held.add if event.value else self._held.discard)(event.code)
        if event.type == EV_KEY or event.code in HAT_AXES or event.transition is not None \
                or abs(event.normalized) > STICK_RELEASE:
            self._last_use = event.time
        return True

    def _activate(self, path):
        if path is not None and path != self.active:
            LOG.info("Controller in use: %s (%s)", self._readers[path].name, path)
        self.active = path
        self._held.clear()
        self._last_use = float("-inf")

    def _grabbed_late(self):
        if not self._stopped and self._on_grabbed is not None:
            self._on_grabbed()

    def _lost(self, path, reader, exc):
        if self._stopped or self._readers.get(path) is not reader:
            return
        reader.stop()
        del self._readers[path]
        if path == self.active:
            self._activate(None)
        if self._on_lost is not None:
            self._on_lost(path, exc)
