"""Preparar o sistema, na janela de configurações: abre a janela, e atualiza os avisos dos recursos que dependem dela."""
from __future__ import annotations

from system import system_setup
from ui.common.setup_dialog import SetupDialog, SetupNotice, item_reason
from ui.config.login_setup import LoginSetupDialog
from ui.gtk import GLib


class SystemSetupMixin:
    def setup_reason(self, item):
        """Por que o recurso não funciona neste sistema; None se está pronto."""
        return item_reason(item, self.setup_state)

    def setup_notice(self, item, parent=None):
        """O aviso com "Instalar", que abre a janela com só este item marcado. `parent` devolve a janela de quem o mostra."""
        return SetupNotice(lambda *_: self.open_system_setup(only=(item,), parent=parent() if parent else None))

    def build_system_setup(self, only=None, parent=None, direct=False):
        if only == (system_setup.LOGIN,):
            return LoginSetupDialog(parent or self.win, track=self._track_navigation_window)
        return SetupDialog(None if direct else parent or self.win, selected=only, track=self._track_navigation_window)

    def open_system_setup(self, *_args, only=None, parent=None, direct=False):
        dialog = self.build_system_setup(only, parent, direct)
        dialog.connect("key-press-event", self.on_keyboard_key)
        dialog.show_all()
        dialog.focus_initial()
        if direct:
            self.bring_to_front(dialog)
        dialog.run()
        dialog.destroy()
        if not direct:
            self.refresh_setup_state()

    def refresh_setup_state(self):
        self.setup_state = system_setup.read_state()
        self.update_button_action_labels()
        self.refresh_app_shortcut()
        self.refresh_remap_setup()
        self.refresh_login_state()

    def open_initial_setup(self):
        """Só esta janela, sem as configurações atrás: aberta por cima do Launcher."""
        system_setup.mark_offered()
        self.open_system_setup(direct=True)
        self.win.destroy()
        return GLib.SOURCE_REMOVE

    def offer_system_setup(self):
        """As Configurações abertas antes do Launcher, no AppImage com algo faltando; depois, só pelo botão."""
        if not self.nav_stop.is_set():
            system_setup.mark_offered()
            self.open_system_setup()
        return GLib.SOURCE_REMOVE
