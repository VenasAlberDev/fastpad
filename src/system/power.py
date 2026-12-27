"""Suspender, reiniciar, desligar e encerrar a sessão, por D-Bus: o logind e o gerenciador de sessão do Cinnamon."""
from __future__ import annotations

import logging
import os

LOG = logging.getLogger("fastpad")

SUSPEND, REBOOT, POWER_OFF, LOG_OUT = ACTIONS = ("suspend", "reboot", "poweroff", "logout")
LOGIND_METHODS = {SUSPEND: "Suspend", REBOOT: "Reboot", POWER_OFF: "PowerOff"}
LOGOUT_WITHOUT_ASKING = 1               # o Launcher já perguntou; um programa ainda pode segurar a saída
# Nos testes: o logind é o do sistema real mesmo com HOME e DISPLAY isolados.
BLOCK_VARIABLE = "FASTPAD_NO_POWER"


def perform(action, connect=None):
    """Pede a ação e volta assim que ela for aceita. RuntimeError, com o motivo, se for recusada. Pode demorar (o polkit
    às vezes pede senha): fora da thread da interface."""
    if action not in ACTIONS:
        raise ValueError(action)
    if os.environ.get(BLOCK_VARIABLE):
        raise RuntimeError(f"{BLOCK_VARIABLE} is set")
    # Só aqui: o python3-dbus é opcional, e sem ele o Launcher e o serviço abrem do mesmo jeito.
    try:
        import dbus
        import dbus.bus
    except ImportError as exc:
        raise RuntimeError(str(exc)) from exc
    connect = connect or dbus.bus.BusConnection
    LOG.info("Power action asked: %s", action)
    bus = None
    try:
        if action == LOG_OUT:
            bus = connect(dbus.bus.BUS_SESSION)
            session = bus.get_object("org.gnome.SessionManager", "/org/gnome/SessionManager", introspect=False)
            session.Logout(dbus.UInt32(LOGOUT_WITHOUT_ASKING), dbus_interface="org.gnome.SessionManager")
        else:
            bus = connect(dbus.bus.BUS_SYSTEM)
            manager = bus.get_object("org.freedesktop.login1", "/org/freedesktop/login1", introspect=False)
            getattr(manager, LOGIND_METHODS[action])(
                dbus.Boolean(True), dbus_interface="org.freedesktop.login1.Manager", timeout=120)
    except dbus.DBusException as exc:
        raise RuntimeError(exc.get_dbus_message() or str(exc)) from exc
    finally:
        if bus is not None:
            bus.close()
