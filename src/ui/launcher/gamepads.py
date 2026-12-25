"""Os controles que o Launcher lê: todos os conectados, cada um com o próprio mapeamento de botões."""
from __future__ import annotations

import logging
import os
import threading

from devices import hotplug, identity
from devices.gamepad_group import GamepadGroup
from input import mode as input_mode
from launcher.rules import button_mapping_for_device
from ui.common import timers
from ui.gtk import GLib

LOG = logging.getLogger("fastpad")


class GamepadsMixin:
    def start_gamepads(self):
        """Lê o controle que abriu o Launcher, já, e os outros quando a varredura terminar."""
        self.reader = GamepadGroup(self.process_event, GLib.idle_add,
                                   on_lost=self.on_gamepad_lost, on_found=self.update_pad_focus,
                                   on_grabbed=self.update_pad_focus, triggers=True)
        if self.window.is_active():
            self._set_device_grabbed(True)
        if self.device_path:
            try:
                self.reader.open(self.device_path, self.device_fingerprint)
            except OSError as exc:
                LOG.error("Could not read %s: %s", self.device_path, exc)
        else:
            LOG.info("Launcher opened without a controller; keyboard navigation active")
        self.window_has_focus = self.device_grabbed
        self.watch_gamepads()

    def watch_gamepads(self):
        if os.environ.get("FASTPAD_NO_EVDEV_CAPTURE"):      # testes: nunca um controle real
            return
        self.hotplug = hotplug.HotplugWatcher(
            on_change=self.scan_gamepads, call_soon=GLib.idle_add,
            set_timer=GLib.timeout_add, cancel_timer=timers.cancel)
        self.hotplug.start()
        self.scan_gamepads()

    def scan_gamepads(self, _reason=None):
        """Procura os controles fora da thread da tela: abrir e fechar os dispositivos pode demorar."""
        def scan():
            GLib.idle_add(self.reader.adopt, identity.scan_connected_gamepads())
        threading.Thread(target=scan, name="gamepad-scan", daemon=True).start()

    def stop_gamepads(self):
        if self.hotplug is not None:
            self.hotplug.stop()
            self.hotplug = None
        if self.reader is not None:
            self.reader.stop()

    def update_pad_focus(self):
        """Há controle novo, ou um foi capturado com atraso: o Launcher em foco passa a obedecer a ele."""
        if not self.closed and self.window.is_active():
            self.window_has_focus = self.device_grabbed

    def on_gamepad_lost(self, path, _exc):
        if path == self.device_path:
            self.device_path = None
            self._reset_pressed_buttons()
            self.show_mouse_mode_state()

    def follow_gamepad(self, path):
        """O usuário passou a usar outro controle: o mapeamento e as legendas são os dele."""
        self.device_path = path
        self.device_fingerprint = self.reader.identity(path)
        self.button_mapping = button_mapping_for_device(self.config, self.device_fingerprint)
        self.show_mouse_mode_state()
        self._reset_pressed_buttons()
        if self.input_tracker.mode == input_mode.GAMEPAD:
            self._on_input_mode_changed(input_mode.GAMEPAD)

    def _reset_pressed_buttons(self):
        """Nada do que estava apertado no outro controle pode completar um atalho neste."""
        self.pad_shortcut.reset()
        self.shortcut_pressed.clear()
        self.shortcut_combo_active = False
        for source in self.shortcut_pending_sources.values():
            timers.cancel(source)
        self.shortcut_pending_sources.clear()
        self.stick_during_transition.clear()
        self.stop_hold()
