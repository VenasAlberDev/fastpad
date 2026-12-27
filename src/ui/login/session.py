"""A sessão está à frente? Em segundo plano, o controle é de quem está: o login e o bloqueio podem estar abertos juntos."""
from __future__ import annotations

import logging

from ..gtk import Gio, GLib

LOG = logging.getLogger("fastpad.login")
LOGIN, LOGIN_PATH = "org.freedesktop.login1", "/org/freedesktop/login1"


class Session:
    """A sessão gráfica no logind: `on_change(ativa)` quando a pessoa troca de usuário ou de terminal, e volta."""

    def __init__(self, on_change):
        self.active, self.on_change = True, on_change
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            _name, path = self._get(f"{LOGIN_PATH}/user/self", "User", "Display")   # a gráfica, seja quem for que nos abriu
            self.bus.signal_subscribe(LOGIN, "org.freedesktop.DBus.Properties", "PropertiesChanged", path, None,
                                      Gio.DBusSignalFlags.NONE, self._changed)
            self.active = self._get(path, "Session", "Active")
        except GLib.Error as exc:
            LOG.warning("Could not follow the session in logind: %s", exc)

    def _get(self, path, kind, name):
        return self.bus.call_sync(LOGIN, path, "org.freedesktop.DBus.Properties", "Get",
                                  GLib.Variant("(ss)", (f"{LOGIN}.{kind}", name)), None, Gio.DBusCallFlags.NONE, 2000,
                                  None).unpack()[0]

    def _changed(self, _bus, _sender, _path, _interface, _signal, values):
        active = values.unpack()[1].get("Active")
        if active is not None and active != self.active:
            self.active = active
            self.on_change(active)
