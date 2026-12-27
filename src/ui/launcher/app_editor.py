"""O configurador aberto a partir do Launcher: configurações, editor de um iniciador, janela Bluetooth e Preparar o sistema."""
from __future__ import annotations

import logging

from config.store import STORE
from launcher.rules import TAB_MODES
from system import instance, system_setup
from system.sounds import PLAYER
from ui.gtk import Gdk, GLib

LOG = logging.getLogger("fastpad")


class AppEditorMixin:
    app_editor_shown = False        # a janela por cima já segurou a trava do configurador

    def open_settings(self, *_args):
        """Open the settings editor and hand over the controller device path."""
        device_path = self.device_path
        LOG.info("Opening the settings window through the gear button; controller=%s", device_path)
        if self.app_editor_active:
            # 0.11.1: o editor do iniciador é outro processo e segura o lock do configurador; sem fechá-lo
            # o novo configurador saía na hora e "nada acontecia".
            self.stop_app_editor()
        # Release the event device before the settings process opens its own reader.
        self.close(to="settings")
        try:
            instance.start(instance.config_command(self.input_tracker.mode, device_path))
        except OSError as exc:
            LOG.exception("Could not open the settings window")
            PLAYER.play("error")
            print(f"FastPad: could not open the settings: {exc}", flush=True)

    def offer_system_setup(self):
        """Na primeira vez que o Launcher do AppImage abre com algo faltando no sistema, Preparar o sistema vem por cima. Quem a
        marca como oferecida é ela mesma, ao abrir."""
        if self.closed or self.app_editor_active or self.mode not in TAB_MODES or not system_setup.should_offer():
            return GLib.SOURCE_REMOVE
        LOG.info("Something is missing in the system: opening Prepare the system over the Launcher")
        self.open_over_launcher(instance.setup_command(self.input_tracker.mode, self.device_path))
        return GLib.SOURCE_REMOVE

    def stop_app_editor(self):
        """Fecha o editor do iniciador (sem salvar) e espera o processo soltar o lock do configurador."""
        process = self.app_editor_process
        self.app_editor_process = None
        self.app_editor_active = False
        if process is None or process.poll() is not None:
            return
        LOG.info("Closing the launcher entry editor to open the settings")
        if not instance.stop(process):
            LOG.warning("The launcher entry editor did not exit")

    def edit_selected_app(self, *_args):
        """Open the per-app editor without closing this Launcher window."""
        if self.closed or self.mode != "picker" or not self.apps or self.app_editor_active:
            return
        PLAYER.play("press")            # não há botão na tela para o Y, e a janela demora a aparecer
        index = max(0, min(self.selection, len(self.apps) - 1))
        app_name = str(self.apps[index].get("name", "Aplicativo"))
        device_path = self.device_path
        LOG.info("Opening the launcher entry editor %s (index %s) without closing the Launcher", app_name, index)
        self.open_over_launcher(
            instance.config_command(self.input_tracker.mode, device_path, edit_app_index=index))

    def open_over_launcher(self, command):
        """Abre o configurador (editor de um iniciador, Bluetooth ou Preparar o sistema) por cima desta janela, que o espera fechar."""
        try:
            self.app_editor_process = instance.start(command)
        except OSError as exc:
            self.app_editor_process = None
            LOG.exception("Could not open the window over the Launcher")
            PLAYER.play("error")
            print(f"FastPad: could not open the window: {exc}", flush=True)
            return

        self.app_editor_active = True
        self.cancel_app_request()       # um aplicativo que abrisse agora deixaria o editor sem o Launcher
        self.app_editor_shown = False
        self.app_editor_name = self.apps[self.selection].get("name") if self.selection < len(self.apps) else None
        # Keep the original window alive beneath the editor. It stops reacting
        # to controller events until the child editor exits.
        self.window.set_keep_above(False)
        self._release_keyboard()      # o editor (outro processo) precisa do teclado
        GLib.timeout_add(200, self._poll_app_editor)

    def close_app_editor_by_shortcut(self):
        """Atalho global com o editor do iniciador aberto: fecha só o editor (sem salvar) e volta ao Launcher."""
        LOG.info("Global shortcut: closing the launcher entry editor and going back to the Launcher")
        process = self.app_editor_process
        if process is not None and process.poll() is None and not instance.stop(process):
            LOG.warning("The launcher entry editor did not exit")
        self._poll_app_editor(stopped=True)
        return GLib.SOURCE_REMOVE

    def _editor_window_closed(self):
        """A janela fechou, com tudo gravado e o controle solto, e o processo só espera o último som: a trava já está livre."""
        held = instance.config_window_is_open()
        closed = self.app_editor_shown and not held
        self.app_editor_shown = self.app_editor_shown or held
        return closed

    def _poll_app_editor(self, stopped=False):
        if self.closed:
            # 0.11.1: o Launcher já fechou (ex.: abriu as configurações com o editor aberto). Antes, ao
            # terminar o editor este timer reconstruía a janela JÁ fechada: sobrava um Launcher preto.
            self.app_editor_active = False
            return GLib.SOURCE_REMOVE
        process = self.app_editor_process
        if process is None:
            self.app_editor_active = False
            return GLib.SOURCE_REMOVE
        if process.poll() is None and not self._editor_window_closed():
            return GLib.SOURCE_CONTINUE

        return_code = process.returncode
        self.app_editor_process = None
        self.app_editor_active = False
        self.icon_finder.clear()      # o editor pode ter ficado aberto enquanto se instalava um programa
        if return_code not in (0, None) and not stopped:
            LOG.warning("Launcher entry editor exited with code %s", return_code)

        try:
            latest = STORE.load()
            previous_name = self.app_editor_name if self.card_indices else None     # numa categoria vazia, nada se editou
            previous_apps = list(self.apps)
            previous_rail = self.category_look()
            running_names = {previous_apps[i].get("name") for i in self.running_app_indices if i < len(previous_apps)}
            self.config.update(latest)
            PLAYER.configure(self.config)
            self.apps = list(latest.get("applications", []))
            if self.apps:
                self.selection = next(
                    (i for i, app in enumerate(self.apps) if app.get("name") == previous_name),
                    max(0, min(self.selection, len(self.apps) - 1)),
                )
            else:
                self.selection = 0
            self.current_app = None
            self.load_categories()
            if previous_name is not None:
                self.follow_selected_app()          # o aplicativo editado pode ter mudado de categoria
            if self.selection not in self.card_indices:
                self.restore_card()
            self.remember_card()
            self.programs_menu = None               # como os ícones: pode haver programa novo
            # 0.13.2: só reconstrói o seletor se o que aparece nos cartões mudou. Reconstruir sempre fazia os
            # cartões voltarem à altura base por um instante (o "pulinho").
            if (self.category_look() != previous_rail
                    or [self._card_look(app) for app in previous_apps] != [self._card_look(app) for app in self.apps]):
                self.running_app_indices = {
                    i for i, app in enumerate(self.apps) if app.get("name") in running_names}
                self.closing_app_indices.clear()
                self.closed_flash.clear()
                self.view_ready = False
                self.view_transitioning = False
                self.stick_during_transition.clear()
                self.shortcut_during_transition = None
                self.render_picker(initial=True)
            self.window.deiconify()
            self.window.present()
            self.window.grab_focus()
            if self.window.get_window() is not None:
                self.window.get_window().focus(Gdk.CURRENT_TIME)
            self.focus_acquired = False
            self.start_focus_acquisition()      # foco garantido (e recaptura de teclado/controle)
            LOG.info("Launcher restored after editing; applications loaded=%s", len(self.apps))
        except Exception:
            LOG.exception("Failed to reload the choices after editing the launcher entry")
            self.window.deiconify()
            self.window.present()
            self.window.grab_focus()
            if self.window.get_window() is not None:
                self.window.get_window().focus(Gdk.CURRENT_TIME)
            self.focus_acquired = False
            self.start_focus_acquisition()
        self.app_editor_name = None
        return GLib.SOURCE_REMOVE
