"""A janela da tela de login: não há gerenciador de janelas, então ela se posiciona e pega o teclado sozinha."""
from __future__ import annotations

import logging
import sys

from system import login_files
from system.sounds import PLAYER
from ..gtk import Gdk, GLib, Gtk
from .conversation import Conversation
from .machine import STATUS_SECONDS, machine_state, system_identity
from .pad import ScreenPad
from .physical_keyboard import ScreenKeyboard
from .screen import LoginScreen
from .session import Session
from .takeover import leave_behind, main_monitor, screen_picture

LOG = logging.getLogger("fastpad.login")
BACK = 10               # o código de saída que pede a tela original de volta (login-screen.sh)


class LoginWindow:
    def __init__(self, service, on_ready=None, before=None):
        """`before`: o `Takeover` que fechou a tela original; a nossa abre na janela que a cobriu, e pode devolvê-la."""
        self.status, self.on_ready, self.before = 0, on_ready, before
        self.conversation = Conversation(service, self.close, leave=self.give_back if before else None)
        # O fundo é o de quem já vem escolhido, o último a entrar; trocar de pessoa na lista não o troca.
        self.photo = login_files.published(self.conversation.login, login_files.BACKGROUND)
        PLAYER.configure(login_files.sound_settings(self.conversation.login))
        self.display = Gdk.Display.get_default()
        self.window = before.curtain.window if before else Gtk.Window(type=Gtk.WindowType.TOPLEVEL, decorated=False,
                                                                      title="FastPad")
        self.window.connect("map-event", self._shown)
        self.window.connect("delete-event", lambda *_event: True)
        self.pad = self.screen = self.provider = None
        self._fill()
        self.display.get_default_screen().connect("monitors-changed", lambda _screen: GLib.idle_add(self._fit))
        self.window.show_all()
        self.window.get_window().set_cursor(Gdk.Cursor.new_from_name(self.display, "default"))
        if before:
            self._shown()                   # a janela já estava à vista
            before.curtain.lift(self.screen)
        GLib.timeout_add_seconds(STATUS_SECONDS, self._refresh_status)

    def _fill(self):
        """A tela, no tamanho do monitor principal; os outros ficam com o fundo do servidor gráfico."""
        area, density = main_monitor(self.display)
        self.area = area.x, area.y, area.width, area.height
        screen = LoginScreen(area.width, area.height, self.conversation.act, density, photo=self.photo)
        if self.provider is not None:
            Gtk.StyleContext.remove_provider_for_screen(self.display.get_default_screen(), self.provider)
        self.provider = screen.scale.provider()
        Gtk.StyleContext.add_provider_for_screen(self.display.get_default_screen(), self.provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.window.set_default_size(area.width, area.height)
        self.window.move(area.x, area.y)
        self.window.resize(area.width, area.height)
        self.window.add(screen)
        self.screen = screen
        self.keyboard = ScreenKeyboard(screen, self.window) if self.pad is None else self.keyboard
        self.keyboard.screen = screen
        if self.pad is None:
            self.pad = ScreenPad(screen, on_connected=self._pad_connected)
            self.pad.start()
            self.session = Session(self.pad.set_grabbed)     # com outra pessoa à frente, o controle é da sessão dela
            self.pad.set_grabbed(self.session.active)
            keymap = Gdk.Keymap.get_for_display(self.display)
            keymap.connect("state-changed", lambda keymap: self.screen.update(caps=keymap.get_caps_lock_state()))
            self.conversation.start(screen, caps=keymap.get_caps_lock_state(), family=self.before.family if self.before else "",
                                    **system_identity(), **machine_state())
        else:
            self.pad.screen = self.conversation.screen = screen

    def _fit(self):
        """Um monitor chegou, saiu ou mudou de tamanho: a tela é refeita no novo, com o que já estava nela."""
        area, _density = main_monitor(self.display)
        if (area.x, area.y, area.width, area.height) == self.area:
            return
        old = self.screen
        self.window.remove(old)
        self._fill()
        self.screen.update(**{name: getattr(old.state, name) for name in old.state.__dataclass_fields__})
        old.destroy()
        self.window.show_all()

    def _refresh_status(self):
        self.screen.update(**machine_state())
        return True

    def _pad_connected(self, family):
        """Há controle: o teclado da tela já aparece, se ninguém começou a digitar no físico."""
        if not self.screen.state.typed and not self.screen.state.family:
            self.screen.update(family=family)

    def _shown(self, *_event):
        self.window.get_window().focus(Gdk.CURRENT_TIME)
        if self.on_ready is not None:
            self.on_ready()
            self.on_ready = None
            LOG.info("Login screen shown")
        return False

    def close(self):
        if self.before and self.status != BACK:
            leave_behind()                  # a foto da original não volta a aparecer depois de entrar
        self.pad.stop()
        Gtk.main_quit()

    def give_back(self):
        """A original de volta. A nossa imagem fica no fundo até ela aparecer."""
        LOG.info("Going back to the original login screen")
        self.conversation.service.cancel()
        leave_behind(screen_picture())
        self.status = BACK
        self.close()

    def _broken(self, kind, error, trace):
        """Um erro num aviso do GTK não derruba o programa: aqui derruba, para a tela original assumir."""
        LOG.critical("The login screen failed", exc_info=(kind, error, trace))
        self.status = 1
        self.close()

    def run(self) -> int:
        sys.excepthook = self._broken
        Gtk.main()
        return self.status
