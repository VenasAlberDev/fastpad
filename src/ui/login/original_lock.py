"""O bloqueio original do Cinnamon, lido e preenchido pela acessibilidade (AT-SPI). Quem confere a senha é ele.

A árvore dele, no 6.4.2 e no 6.6.1: o campo da senha, os botões (desbloquear e, se permitido, trocar de usuário) e três
avisos, nesta ordem: Caps Lock, erro e informação. Os textos já vêm traduzidos: vale a posição.

Pelo D-Bus, sem a `libatspi`: ela atende os avisos dos programas no meio de uma chamada, e trava esperando a si mesma.
"""
from __future__ import annotations

import logging
from typing import NamedTuple

from ..gtk import Gio, GLib

LOG = logging.getLogger("fastpad.lock")
TIMEOUT = 700                                       # ms: bloqueio que não responde não segura a nossa tela
ATSPI, PROPERTIES = "org.a11y.atspi", "org.freedesktop.DBus.Properties"
REGISTRY, ROOT = "org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root"
REGISTRY_PATH, TYPING = "/org/a11y/atspi/registry", "object:text-changed"
LABEL, PASSWORD, BUTTON = 29, 40, 43                # AtspiRole
DEFUNCT, SENSITIVE, SHOWING = 6, 24, 25             # AtspiStateType
MOST_NODES = 400                                    # a árvore do bloqueio tem umas 60


class Reading(NamedTuple):
    awake: bool                 # o campo da senha está à vista; sem uso, o original o esconde e o esvazia
    busy: bool                  # conferindo a senha
    typed: int                  # quantos caracteres, também os do teclado físico
    caps: str = ""
    error: str = ""
    info: str = ""


class NotThere(Exception):
    """O bloqueio não está na acessibilidade, saiu ou tem outra forma."""


class Slow(NotThere):
    """Ele está lá, mas ocupado: refazendo a janela para outro monitor, por exemplo."""


def accessibility_bus():
    """O barramento próprio da acessibilidade; o endereço vem do da sessão."""
    session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    address = session.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress", None, None,
                                Gio.DBusCallFlags.NONE, TIMEOUT * 3, None).unpack()[0]
    flags = Gio.DBusConnectionFlags
    bus = Gio.DBusConnection.new_for_address_sync(
        address, flags.AUTHENTICATION_CLIENT | flags.MESSAGE_BUS_CONNECTION, None, None)
    bus.set_exit_on_close(False)
    return bus


class OriginalLock:
    def __init__(self, pid, bus=None):
        """`pid`: o processo dono de `org.cinnamon.ScreenSaver`; a senha não vai para outro. NotThere se faltar algo."""
        try:
            self.bus = bus or accessibility_bus()
        except GLib.Error as exc:
            raise NotThere(exc.message) from exc
        self.owner, self.listening = self._owner(pid), 0
        nodes = list(self._walk(ROOT))
        fields = [index for index, (_path, role) in enumerate(nodes) if role == PASSWORD]
        if not fields:
            raise NotThere("the lock has no password field")
        self.field = nodes[fields[-1]][0]                   # ao trocar de monitor, o novo entra depois do antigo
        after = nodes[fields[-1] + 1:]
        labels = [index for index, (_path, role) in enumerate(after) if role == LABEL][:3]
        if len(labels) < 3:
            raise NotThere("the lock has no messages")
        self.labels = [after[index][0] for index in labels]
        self.buttons = [path for path, role in after[:labels[0]] if role == BUTTON]

    def listen(self, typed):
        """`typed(quantos)`, na linha da tela, assim que o texto do campo muda: com ele dormindo, uma leitura demora mais de
        100 ms. O aviso é só deste programa. O que ele traz do texto não é usado. False: vale só a leitura de tempos em tempos."""
        def changed(_bus, _sender, _path, _interface, _signal, values):
            kind, start, length = values.unpack()[:3]
            typed(start + length if kind.startswith("insert") else start)
        self.listening = self.bus.signal_subscribe(self.owner, f"{ATSPI}.Event.Object", "TextChanged", self.field, None,
                                                   Gio.DBusSignalFlags.NONE, changed)
        try:
            self._call(REGISTRY, REGISTRY_PATH, REGISTRY, "RegisterEvent", GLib.Variant("(sass)", (TYPING, [], self.owner)))
            return True
        except NotThere as exc:
            LOG.info("The original lock will not announce what is typed (%s)", exc)
            return False

    def forget(self):
        """Fim do bloqueio: ninguém mais precisa dos avisos."""
        if self.listening:
            self.bus.signal_unsubscribe(self.listening)
            self.listening = 0
            self.bus.call(REGISTRY, REGISTRY_PATH, REGISTRY, "DeregisterEvent", GLib.Variant("(s)", (TYPING,)), None,
                          Gio.DBusCallFlags.NO_AUTO_START, TIMEOUT, None, None)

    # --- D-Bus -------------------------------------------------------------------------------------------------
    def _call(self, name, path, interface, method, arguments=None):
        try:
            return self.bus.call_sync(name, path, interface, method, arguments, None, Gio.DBusCallFlags.NO_AUTO_START,
                                      TIMEOUT, None).unpack()
        except GLib.Error as exc:
            slow = exc.matches(Gio.io_error_quark(), Gio.IOErrorEnum.TIMED_OUT)
            raise (Slow if slow else NotThere)(exc.message) from exc

    def _ask(self, path, interface, method, arguments=None):
        return self._call(self.owner, path, f"{ATSPI}.{interface}", method, arguments)[0]

    def _property(self, path, interface, name):
        return self._call(self.owner, path, PROPERTIES, "Get", GLib.Variant("(ss)", (f"{ATSPI}.{interface}", name)))[0]

    def _owner(self, pid):
        for name, _path in self._call(REGISTRY, ROOT, f"{ATSPI}.Accessible", "GetChildren")[0]:
            try:
                found = self._call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                   "GetConnectionUnixProcessID", GLib.Variant("(s)", (name,)))[0]
            except NotThere:                                # um programa que acabou de sair
                continue
            if found == pid:
                return name
        raise NotThere("the lock is not in the accessibility tree")

    def _walk(self, root):
        """(caminho, papel) de cada item, na ordem da tela."""
        waiting, seen = [root], 0
        while waiting and seen < MOST_NODES:
            path, seen = waiting.pop(), seen + 1
            yield path, self._ask(path, "Accessible", "GetRole")
            waiting += [child for name, child in reversed(self._ask(path, "Accessible", "GetChildren")) if name == self.owner]

    # --- o que ele mostra ------------------------------------------------------------------------------------------
    @property
    def can_switch(self) -> bool:
        return len(self.buttons) > 1

    def _count(self):
        return self._property(self.field, "Text", "CharacterCount")

    def read(self) -> Reading:
        low = self._ask(self.field, "Accessible", "GetState")[0]
        if not low or low >> DEFUNCT & 1:
            raise NotThere("the lock is gone")
        awake, busy = bool(low >> SHOWING & 1), not low >> SENSITIVE & 1
        # A contagem antes dos textos: ao conferir, ele apaga o erro anterior e só depois esvazia o campo.
        typed = self._count()
        if not awake and not busy:                          # a noite toda assim: só o necessário
            return Reading(False, False, typed, error=self._text(self.labels[1]))
        return Reading(awake, busy, typed, *(self._text(label) for label in self.labels))

    def _text(self, label):
        return self._property(label, "Accessible", "Name").strip()

    # --- o que se faz nele --------------------------------------------------------------------------------------------
    def insert(self, text):
        """No fim: o cursor do campo acompanha, e o teclado físico continua dali."""
        self._must(self._ask(self.field, "EditableText", "InsertText",
                             GLib.Variant("(isi)", (self._count(), text, len(text.encode())))))

    def erase(self):
        count = self._count()
        if count:
            self._must(self._ask(self.field, "EditableText", "DeleteText", GLib.Variant("(ii)", (count - 1, count))))

    def confirm(self):
        self._must(self._ask(self.field, "Action", "DoAction", GLib.Variant("(i)", (0,))))

    def switch_user(self):
        self._must(self._ask(self.buttons[1], "Action", "DoAction", GLib.Variant("(i)", (0,))))

    @staticmethod
    def _must(done):
        if not done:
            raise NotThere("the lock refused the request")
