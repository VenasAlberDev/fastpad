"""Conexão própria com o barramento D-Bus da sessão, sem GTK, para falar com o Cinnamon e o Muffin.

Cada chamada abre a sua e a fecha: assim pode ser feita em qualquer thread."""
from __future__ import annotations

import os

try:
    import dbus
    import dbus.bus
    import dbus.exceptions
    import dbus.mainloop.glib
except Exception:  # pragma: no cover - sem o python3-dbus, o que depende dele aparece como indisponível
    dbus = None


class BusError(Exception):
    """`name`: o nome D-Bus do erro ("" se nem houve conexão)."""

    def __init__(self, name: str, detail: str):
        super().__init__(detail or name)
        self.name, self.detail = name, detail


def connect(listen=False):
    """`listen`: para receber sinais, entregues no laço principal do GLib. Quem a pede a fecha."""
    if dbus is None:
        raise BusError("", "python3-dbus is missing")
    address = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or (
        f"unix:path={os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'}/bus")
    try:
        connection = dbus.bus.BusConnection(
            address, mainloop=dbus.mainloop.glib.DBusGMainLoop() if listen else None)
    except dbus.exceptions.DBusException as exc:
        raise BusError("", str(exc)) from exc
    connection.set_exit_on_disconnect(False)         # o barramento que cai não derruba o programa
    return connection


def call(service: str, path: str, interface: str, method: str, *args, timeout: float):
    """Chama e espera a resposta. BusError se não der."""
    connection = connect()
    try:
        proxy = connection.get_object(service, path, introspect=False)
        return dbus.Interface(proxy, interface).get_dbus_method(method)(*args, timeout=timeout)
    except dbus.exceptions.DBusException as exc:
        raise BusError(exc.get_dbus_name() or "", exc.get_dbus_message() or str(exc)) from exc
    finally:
        connection.close()
