"""Foco da janela e captura exclusiva do teclado e do controle."""
from __future__ import annotations

import logging
import time

from system import x11_windows
from ui.common import timers
from ui.gtk import Gdk, GLib

LOG = logging.getLogger("fastpad")


class FocusMixin:
    """O Launcher só age com o foco: pede, confere e insiste; ao ganhar, captura as entradas; ao perder, solta."""

    @property
    def device_grabbed(self):
        return self.reader is not None and self.reader.grabbed

    def _set_device_grabbed(self, enabled):
        """Keep other processes from receiving this controller while the Launcher is active."""
        return self.reader is not None and self.reader.set_grabbed(enabled and not self.closed)

    warning = None                      # o aviso aberto sobre a tela (`warn`), que fica com o controle

    # Instantes (ms, acumulados) das verificações de foco depois do pedido inicial.
    FOCUS_CHECKS_MS = (150, 250, 400, 600, 800)

    def _x11_server_time(self):
        """Horário do servidor X: sem ele o gerenciador de janelas trata o pedido de foco como
        não-solicitado (prevenção de roubo de foco) e só pisca a janela."""
        try:
            from gi.repository import GdkX11
            return GdkX11.x11_get_server_time(self.window.get_window())
        except Exception:
            return Gdk.CURRENT_TIME

    def request_focus(self):
        stamp = self._x11_server_time()
        self.window.present_with_time(stamp)
        gdk_window = self.window.get_window()
        if gdk_window is not None:
            gdk_window.focus(stamp)
        return stamp

    def _external_activate(self):
        """Último recurso quando o gerenciador ignora present(): pede a ativação pela API do WM."""
        try:
            from gi.repository import GdkX11
            xid = GdkX11.X11Window.get_xid(self.window.get_window())
        except Exception:
            return False
        tool = x11_windows.request_activation(xid)
        if tool is None:
            return False
        LOG.info("FOCUS launcher external activation through %s", tool)
        return True

    def toggle_by_shortcut(self):
        """Atalho global com o Launcher já aberto: com o editor do iniciador por cima, fecha só o editor; senão traz de volta ao
        foco e, se já está em foco, fecha."""
        if self.closed:
            return
        if self.app_editor_active:
            self.close_app_editor_by_shortcut()
            return
        if self.window.is_active():
            self.close_by_shortcut()
            return
        LOG.info("Global shortcut: bringing the Launcher back to focus")
        self.bring_back()

    def bring_back(self):
        """De volta ao foco. Com outra janela do FastPad por cima, quem vem para a frente é ela, a pedido de quem chamou."""
        if self.closed or self.app_editor_active:
            return
        self.focus_acquired = False
        self.start_focus_acquisition()

    def close_by_shortcut(self):
        LOG.info("Global shortcut: closing the Launcher")
        if self.app_editor_active:
            self.stop_app_editor()
        self.close()
        return GLib.SOURCE_REMOVE

    def start_focus_acquisition(self):
        """O Launcher tem que receber o foco (e, com ele, os inputs) ao aparecer: pede, verifica e insiste."""
        self._focus_source = timers.cancel(getattr(self, "_focus_source", None))   # nova tentativa no lugar da atual
        self.request_focus()
        self._focus_source = None
        self._schedule_focus_check(0)

    def _schedule_focus_check(self, index):
        if index >= len(self.FOCUS_CHECKS_MS):
            return
        delay = self.FOCUS_CHECKS_MS[index] - (self.FOCUS_CHECKS_MS[index - 1] if index else 0)
        self._focus_source = GLib.timeout_add(delay, self._focus_check, index)

    def _focus_check(self, index):
        self._focus_source = None
        if self.closed:
            return GLib.SOURCE_REMOVE
        if self.window.is_active():
            if not self.focus_acquired:
                LOG.info("FOCUS launcher got the focus (check %d)", index)
            self.focus_acquired = True
            self._grab_inputs()      # garante a captura mesmo se o evento focus-in não a fez
            if not self.keyboard_grabbed and index < len(self.FOCUS_CHECKS_MS) - 1:
                self._schedule_focus_check(index + 1)
            return GLib.SOURCE_REMOVE
        LOG.debug("FOCUS launcher still without focus (check %d); retrying", index)
        self.request_focus()
        if index >= 1:
            self._external_activate()
        if index == len(self.FOCUS_CHECKS_MS) - 1:
            LOG.warning("FOCUS launcher did not get the window manager focus after %d attempts",
                        index + 2)
        else:
            self._schedule_focus_check(index + 1)
        return GLib.SOURCE_REMOVE

    # --- captura de entrada: ao tomar o foco o Launcher captura TECLADO e CONTROLE ---------------
    def _keyboard_seat(self):
        display = Gdk.Display.get_default()
        return display.get_default_seat() if display is not None else None

    def _grab_keyboard(self):
        """Grab do teclado no Gdk.Seat: as teclas vão só para o Launcher (não para jogos/outros apps)."""
        if self.closed or self.keyboard_grabbed:
            return self.keyboard_grabbed
        gdk_window = self.window.get_window()
        if gdk_window is None or not gdk_window.is_viewable():
            return False          # janela ainda não está na tela: tenta de novo na próxima verificação
        seat = self._keyboard_seat()
        if seat is None:
            return False
        status = seat.grab(gdk_window, Gdk.SeatCapabilities.KEYBOARD, True, None, None, None, None)
        if status == Gdk.GrabStatus.SUCCESS:
            self.keyboard_grabbed = True
            LOG.info("Exclusive keyboard grab active")
        else:
            LOG.warning("Could not grab the keyboard (%s); trying again at the next focus check",
                        status.value_nick if hasattr(status, "value_nick") else status)
        return self.keyboard_grabbed

    def _release_keyboard(self):
        if not self.keyboard_grabbed:
            return
        self.keyboard_grabbed = False
        seat = self._keyboard_seat()
        if seat is not None:
            try:
                seat.ungrab()
            except Exception:
                LOG.debug("Failed to release the keyboard grab", exc_info=True)
        LOG.info("Exclusive keyboard grab released")

    def _grab_inputs(self):
        """Captura teclado e controle (idempotente); nunca depois de fechado."""
        if self.closed:
            return False
        self.window_has_focus = self._set_device_grabbed(True)
        self._grab_keyboard()
        return True

    def on_grab_broken(self, *_args):
        self.keyboard_grabbed = False
        LOG.debug("Keyboard grab broken by another client")
        return False

    def _release_keep_above_if_unfocused(self):
        if not self.closed and not self.window.is_active():
            self.window.set_keep_above(False)
        return GLib.SOURCE_REMOVE

    def on_window_focus_in(self, *_args):
        self.focus_acquired = True
        self.window.set_keep_above(True)
        started = time.monotonic()
        LOG.debug("FOCUS launcher-dialog IN begin mode=%s closed=%s device=%s grabbed=%s",
                  self.mode, self.closed, self.device_path, self.device_grabbed)
        # Fail closed: never dispatch gamepad input unless EVIOCGRAB succeeded.
        self.window_has_focus = self._set_device_grabbed(True)
        self._grab_keyboard()
        LOG.debug("FOCUS launcher-dialog IN end grabbed=%s elapsed_ms=%.2f",
                  self.window_has_focus, (time.monotonic()-started)*1000)
        return False

    def on_window_focus_out(self, *_args):
        if self.warning is not None:
            return False                    # o foco foi para o aviso do próprio Launcher, que precisa do controle
        self.window.set_keep_above(False)   # fora de foco não pode ficar em primeiro plano
        self._release_keyboard()
        started = time.monotonic()
        LOG.debug("FOCUS launcher-dialog OUT begin mode=%s device=%s grabbed=%s",
                  self.mode, self.device_path, self.device_grabbed)
        self.window_has_focus = False
        self.pad_shortcut.reset()
        self.held_key = None
        self.stop_hold()
        self._set_device_grabbed(False)
        LOG.debug("FOCUS launcher-dialog OUT end grabbed=%s elapsed_ms=%.2f",
                  self.device_grabbed, (time.monotonic()-started)*1000)
        return False
