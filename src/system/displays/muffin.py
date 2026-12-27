"""As telas pelo Muffin, o gerenciador de janelas do Cinnamon (`org.cinnamon.Muffin.DisplayConfig`), sem GTK.

Cada leitura ou troca abre a própria conexão e a fecha: pode rodar em qualquer thread. A troca bloqueia por cerca de um
segundo; quem tem tela a chama fora da thread dela.
"""
from __future__ import annotations

import logging
import time
from typing import Callable

from ..session_bus import BusError, call, connect, dbus
from .rules import LAYOUT_ENLARGED, DisplayState, Layout, Mode, Monitor, Placement, same_layout

LOG = logging.getLogger("fastpad.displays")

BUS_NAME = "org.cinnamon.Muffin.DisplayConfig"
OBJECT_PATH = "/org/cinnamon/Muffin/DisplayConfig"
READ_TIMEOUT_S = 5.0
APPLY_TIMEOUT_S = 20.0
SETTLE_S, SETTLE_PAUSE_S = 2.0, 0.2      # quanto se confere uma troca, e de quanto em quanto tempo
SETTLE_RETRIES = 3

# Métodos do Muffin. `PERSISTENT` grava em `cinnamon-monitors.xml`, depois de um diálogo do próprio Cinnamon.
VERIFY, TEMPORARY, PERSISTENT = 0, 1, 2

UNAVAILABLE, STALE, REFUSED = "unavailable", "stale", "refused"
_GONE = ("", "org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner",
         "org.freedesktop.DBus.Error.NoReply", "org.freedesktop.DBus.Error.Disconnected",
         "org.freedesktop.DBus.Error.UnknownObject", "org.freedesktop.DBus.Error.UnknownMethod")


class DisplayError(Exception):
    """`kind`: sem o Muffin (UNAVAILABLE), as telas mudaram desde a leitura (STALE) ou pedido recusado (REFUSED)."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind, self.detail = kind, detail


def _call(method: str, *args, timeout: float):
    try:
        return call(BUS_NAME, OBJECT_PATH, BUS_NAME, method, *args, timeout=timeout)
    except BusError as exc:
        if exc.name in _GONE:
            raise DisplayError(UNAVAILABLE, exc.detail) from exc
        raise DisplayError(STALE if "stale" in exc.detail.lower() else REFUSED, exc.detail) from exc


def _mode(raw) -> Mode:
    mode_id, width, height, rate, scale, scales, extra = raw
    return Mode(str(mode_id), int(width), int(height), float(rate), bool(extra.get("is-preferred", False)),
                bool(extra.get("is-interlaced", False)), float(scale), tuple(float(each) for each in scales))


def _monitor(raw) -> Monitor:
    (connector, vendor, product, serial), modes, extra = raw
    current = next((str(mode[0]) for mode in modes if mode[6].get("is-current", False)), None)
    return Monitor(str(connector), str(vendor), str(product), str(serial),
                   str(extra.get("display-name", "") or product or connector), tuple(_mode(mode) for mode in modes),
                   bool(extra.get("is-builtin", False)), current)


def _state(raw) -> DisplayState:
    serial, raw_monitors, raw_layout, extra = raw
    monitors = tuple(_monitor(each) for each in raw_monitors)
    current = {monitor.connector: monitor.current_mode or "" for monitor in monitors}
    layout = tuple(
        Placement(int(x), int(y), float(scale), int(transform), bool(primary),
                  tuple((str(spec[0]), current.get(str(spec[0]), "")) for spec in specs))
        for x, y, scale, transform, primary, specs, _extra in raw_layout)
    return DisplayState(int(serial), monitors, layout, int(extra.get("layout-mode", 1)),
                        bool(extra.get("global-scale-required", False)))


def read() -> DisplayState:
    """O estado de agora. DisplayError(UNAVAILABLE) fora do Cinnamon."""
    return _state(_call("GetCurrentState", timeout=READ_TIMEOUT_S))


def _wire(layout: Layout):
    empty = dbus.Dictionary({}, signature="sv")
    return dbus.Array([
        dbus.Struct((dbus.Int32(each.x), dbus.Int32(each.y), dbus.Double(each.scale), dbus.UInt32(each.transform),
                     dbus.Boolean(each.primary),
                     dbus.Array([dbus.Struct((connector, mode, empty), signature="ssa{sv}")
                                 for connector, mode in each.outputs], signature="(ssa{sv})")),
                    signature="iiduba(ssa{sv})")
        for each in layout], signature="(iiduba(ssa{sv}))")


def apply(layout: Layout, serial: int, method: int = TEMPORARY) -> None:
    """Aplica o conjunto inteiro. `serial` é o do estado em que ele foi montado: se as telas mudaram depois, o Muffin
    recusa (STALE), e quem chama lê de novo."""
    if dbus is None:
        raise DisplayError(UNAVAILABLE, "python3-dbus is missing")
    _call("ApplyMonitorsConfig", dbus.UInt32(serial), dbus.UInt32(method), _wire(layout),
          dbus.Dictionary({}, signature="sv"), timeout=APPLY_TIMEOUT_S)


def settle(layout: Layout, pause: Callable[[float], object] = time.sleep) -> None:
    """Confere, depois da troca, se `layout` ficou, e o pede de novo se a escala se perdeu.

    Com uma escala em cada tela, o Muffin relê as telas logo depois da troca e corrige a escala pela densidade da área de
    trabalho, que outro processo do Cinnamon ainda não atualizou: 100% vira 200%. O segundo pedido vale, porque as telas já
    são as certas e só a escala muda. `pause(segundos)` espera; se devolver algo verdadeiro, a conferência para ali."""
    outputs = sorted(output for each in layout for output in each.outputs)
    ends, retries = time.monotonic() + SETTLE_S, SETTLE_RETRIES
    while time.monotonic() < ends:
        try:
            state = read()
            if state.layout_mode != LAYOUT_ENLARGED or sorted(output for each in state.layout for output in each.outputs) != outputs:
                return                          # sem a opção não acontece; com outras telas ou modos, alguém mudou de propósito
            if not same_layout(state.layout, layout):
                if not retries:
                    LOG.warning("Muffin did not keep the scale: %s", state.layout)
                    return
                LOG.info("Muffin changed the scale after the change; asking again: %s", state.layout)
                retries -= 1
                apply(layout, state.serial)
                ends = time.monotonic() + SETTLE_S
        except DisplayError as exc:
            LOG.warning("Could not check the monitors after the change: %s", exc)
        if pause(SETTLE_PAUSE_S):
            return


def watch(on_change: Callable[[], None]) -> Callable[[], None]:
    """Chama `on_change()` no laço principal do GLib quando uma tela é ligada, desligada ou muda. Devolve a função que
    para de avisar. Sem o barramento, não avisa nunca."""
    try:
        connection = connect(listen=True)
    except BusError as exc:
        LOG.info("Cannot watch the monitors: %s", exc)
        return lambda: None
    match = connection.add_signal_receiver(lambda *_args: on_change(), "MonitorsChanged", BUS_NAME,
                                           path=OBJECT_PATH)

    def stop():
        match.remove()
        connection.close()
    return stop
