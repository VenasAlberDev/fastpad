"""Botão do Launcher com o símbolo do Bluetooth: azul com ele ligado, cinza desbotado desligado."""
from __future__ import annotations

import logging
import threading

import cairo

from devices.bluetooth.power_state import read_bluetooth_powered
from launcher.rules import TAB_MODES
from system import instance
from ui.common import timers
from ui.gtk import GLib

LOG = logging.getLogger("fastpad")

POLL_MS = 3000
# O símbolo numa grade de 10 x 16: a haste e as duas pontas à direita.
SYMBOL = ((0.0, 4.0), (10.0, 12.0), (5.0, 16.0), (5.0, 0.0), (10.0, 4.0), (0.0, 12.0))
SYMBOL_SCALE = 1.2


def paint_bluetooth(_area, cr):
    cr.scale(SYMBOL_SCALE, SYMBOL_SCALE)
    cr.translate(-5, -8)
    cr.set_line_width(2.0 / SYMBOL_SCALE)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for x, y in SYMBOL:
        cr.line_to(x, y)
    cr.stroke()


class BluetoothMixin:
    """O botão no Launcher: acompanha o estado do adaptador e abre a janela Bluetooth."""

    def start_bluetooth_watch(self):
        self._query_bluetooth()
        self.bluetooth_source = GLib.timeout_add(POLL_MS, self._query_bluetooth)

    def stop_bluetooth_watch(self):
        self.bluetooth_source = timers.cancel(self.bluetooth_source)

    def _query_bluetooth(self):
        if self.closed:
            return GLib.SOURCE_REMOVE
        if not self.bluetooth_query_in_flight:
            self.bluetooth_query_in_flight = True
            threading.Thread(target=lambda: GLib.idle_add(self.apply_bluetooth_state, read_bluetooth_powered()),
                             name="fastpad-bluetooth-state", daemon=True).start()
        return GLib.SOURCE_CONTINUE

    def apply_bluetooth_state(self, powered):
        self.bluetooth_query_in_flight = False
        if self.closed or powered == self.bluetooth_powered:
            return GLib.SOURCE_REMOVE
        self.bluetooth_powered = powered
        self.show_bluetooth_state()
        return GLib.SOURCE_REMOVE

    def show_bluetooth_state(self):
        if self.bluetooth_button is not None:
            context = self.bluetooth_button.get_style_context()
            (context.add_class if self.bluetooth_powered else context.remove_class)("on")

    def open_bluetooth(self, *_args):
        """Abre a janela Bluetooth por cima, com o Launcher aberto embaixo, como o editor de um iniciador."""
        if self.closed or self.mode not in TAB_MODES or self.app_editor_active:
            return
        if self.changing_displays:           # "Manter?" ficaria embaixo da janela
            return
        device_path = self.device_path
        LOG.info("Opening the Bluetooth window without closing the Launcher; controller=%s", device_path)
        self.open_over_launcher(instance.bluetooth_command(self.input_tracker.mode, device_path))
