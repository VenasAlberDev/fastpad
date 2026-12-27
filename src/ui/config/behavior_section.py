"""Seção "Comportamento": opções gerais, pasta de logs idioma e preparar o sistema."""
from __future__ import annotations

import paths
from config.schema import LANGUAGES      # também a ordem da lista
from i18n import _
from system import user_tools
from ui.common.dialogs import UI_GAP_S
from ui.components.button import Button
from ui.components.check_option import CheckOption
from ui.components.dropdown import Dropdown
from ui.components.section import Section
from ui.gtk import Gtk


def language_names():
    """Os nomes na lista de idiomas: o do sistema no idioma da tela; os outros, cada um no próprio idioma, para quem
    não lê o idioma atual achar o seu."""
    return (_("System"), "Português", "English")


class BehaviorSectionMixin:
    def _build_behavior_section(self, root):
        """O idioma, as opções gerais e a pasta de logs."""
        self.behavior_section = Section(_("Behavior"))
        self.any = CheckOption(_("Open the launcher with any controller"), self.data.get("any_controller", True),
                               self.on_any_controller_toggled)
        self.confirm = CheckOption(_("Show a confirmation before launching the application"),
                                   self.data.get("confirm_before_launch", True))
        # 0.11.1: fechar um app (X no Launcher) também fecha o que ele abriu (ex.: emulador aberto pelo Heroic).
        self.kill_children = CheckOption(
            _("When closing an app, also close the processes it opened"),
            bool(self.data.get("kill_child_processes", True)),
            tooltip=_("Ends the app and everything it started (SIGTERM and, if it does not exit within 2 s, "
                      "SIGKILL). Uncheck to close only the app's process."))
        self.debug = CheckOption(_("Enable debug logs"), self.data["debug_logging"])
        self.behavior_widgets = (self.any, self.confirm, self.kill_children, self.debug)

        # Primeira linha (pedido do teste da beta.15): "Idioma [lista]", o rótulo junto da lista.
        language_row = Gtk.Box(spacing=UI_GAP_S)
        language_label = Gtk.Label(label=_("Language"), xalign=0)
        language_label.set_valign(Gtk.Align.CENTER)
        language_row.pack_start(language_label, False, False, 0)
        self.language_combo = Dropdown(on_select=self.on_language_selected)
        for name in language_names():
            self.language_combo.append_text(name)
        current = self.data.get("language", "system")
        self.language_combo.set_active(LANGUAGES.index(current) if current in LANGUAGES else 0)
        self.language_combo.set_hexpand(False)          # largura natural, colada ao rótulo
        self.language_combo.set_valign(Gtk.Align.CENTER)
        language_row.pack_start(self.language_combo, False, False, 0)
        self.behavior_section.pack_start(language_row, False, False, 0)

        for widget in self.behavior_widgets:
            self.behavior_section.pack_start(widget, False, False, 0)

        # Última linha: a pasta de logs e preparar o sistema.
        logs_row = Gtk.Box(spacing=UI_GAP_S)
        self.open_logs_button = Button(_("Open logs folder"), self.open_logs_folder, size=(190, 44))
        logs_row.pack_start(self.open_logs_button, False, False, 0)
        self.system_setup_button = Button(
            _("Prepare the system"), self.open_system_setup, size=(190, 44),
            tooltip=_("Installs what some features need outside FastPad, or undoes it"))
        logs_row.pack_start(self.system_setup_button, False, False, 0)
        self.behavior_section.pack_start(logs_row, False, False, 0)
        root.pack_start(self.behavior_section, False, False, 0)

    def selected_language(self):
        index = self.language_combo.get_active()
        return LANGUAGES[index] if 0 <= index < len(LANGUAGES) else "system"

    def on_language_selected(self, _index):
        """Os textos das telas são traduzidos quando elas abrem: grava tudo, fecha e reabre no novo idioma, de volta a
        este campo. O serviço se reinicia sozinho (ver launcher/monitor.py). Sem gravar, a lista volta ao anterior."""
        if not self.persist_changes():
            saved = self.saved_data.get("language", "system")
            self.language_combo.set_active(LANGUAGES.index(saved) if saved in LANGUAGES else 0)
            return
        self.restart_for_language = True
        self.win.destroy()


    def open_logs_folder(self, *_args):
        try:
            folder = paths.log_dir()
            user_tools.open_folder(folder)
            self.status.set_text(_("Logs folder opened: {folder}").format(folder=folder))
        except OSError as exc:
            self.status.set_text(_("Could not open the logs folder: {error}").format(error=exc))
