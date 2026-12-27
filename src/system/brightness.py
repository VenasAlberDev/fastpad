"""Brilho da tela embutida, pelo serviço de energia do Cinnamon (`org.cinnamon.SettingsDaemon.Power.Screen`)."""
from __future__ import annotations

import logging

from .session_bus import BusError, call, dbus

LOG = logging.getLogger("fastpad.displays")

SERVICE = "org.cinnamon.SettingsDaemon.Power"
PATH = "/org/cinnamon/SettingsDaemon/Power"
INTERFACE = "org.cinnamon.SettingsDaemon.Power.Screen"
TIMEOUT_S = 3.0
LOWEST = 5                  # %: abaixo disso, há telas que apagam
STEP = 10


def _ask(method, *args) -> int | None:
    try:
        value = int(call(SERVICE, PATH, INTERFACE, method, *args, timeout=TIMEOUT_S))
    except BusError as exc:
        LOG.debug("No screen brightness (%s): %s", method, exc)
        return None
    return value if 0 <= value <= 100 else None


def read() -> int | None:
    """O brilho em %, ou None se nenhuma tela o deixa mudar."""
    return _ask("GetPercentage")


def write(percent: int) -> int | None:
    """Muda o brilho, nunca abaixo de `LOWEST`; devolve o que ficou, ou None se não deu."""
    if dbus is None:
        return None
    return _ask("SetPercentage", dbus.UInt32(max(LOWEST, min(100, int(percent)))))


def _step(change: int) -> bool:
    now = read()
    return now is not None and write(now + change) is not None


def up() -> bool:
    return _step(STEP)


def down() -> bool:
    return _step(-STEP)
