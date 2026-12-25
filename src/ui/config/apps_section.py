"""Seção "Aplicativos": tabela, ações e opção inicial."""
from __future__ import annotations

from config.schema import app_autostart_devices, unknown_application_fields
from i18n import _
from ui.common.dialogs import UI_GAP_S
from ui.components.button import Button
from ui.components.dialog import MessageDialog
from ui.components.dropdown import Dropdown
from ui.components.section import Section
from ui.components.table import Column, Table
from ui.gtk import GLib, Gtk


class AppsSectionMixin:
    DEFAULT_COMBO_WIDTH = 280

    def _build_apps_section(self, root):
        """Tabela de aplicativos, suas ações e a opção inicial."""
        # Título e Ajuda rolam junto com o conteúdo, como nas outras seções.
        self.help_button = Button(_("Help"), self.show_help, style="settings-top-action")
        self.apps_section = Section(_("Applications"), corner=self.help_button)
        root.pack_start(self.apps_section, False, False, 0)

        # a última coluna guarda o que não aparece na tabela: {"shortcut_keys": [...], "shortcut_buttons": [...], "tab": ""}
        # e os campos que outra versão gravou
        self.store = Gtk.ListStore(str, str, str, str, bool, bool, str, object)
        for app in self.data.get("applications", []):
            self.store.append([
                app.get("name", ""), app.get("command", ""), app.get("arguments", ""),
                app.get("icon", ""), bool(app.get("autostart_on_connect", False)),
                bool(app.get("disable_confirmation", False)),
                "\n".join(app_autostart_devices(app)),     # um identificador por linha
                self._hidden_fields(app),
            ])
        self.view = Table(
            self.store, (Column(_("Name"), 0), Column(_("Executable"), 1, 190), Column(_("Arguments"), 2, 150)),
            on_confirm=lambda _row: self.edit_app(), min_height=210)
        self._forward_wheel_to_page(self.view, self.view.scroller)
        self.apps_section.pack_start(self.view.scroller, True, True, 0)
        self.apps_section.pack_start(self.view.hint, False, False, 0)

        # Uma única linha: [Adicionar] [Editar] [Remover] ........ Opção Inicial [seletor]
        row = Gtk.Box(spacing=UI_GAP_S)
        self.action_buttons = []
        for label, callback in (
            (_("Add option"), self.add_app),
            (_("Edit"), self.edit_app),
            (_("Remove"), self.remove_app),
        ):
            button = Button(label, callback, size=(150, 48))
            row.pack_start(button, False, False, 0)
            self.action_buttons.append(button)
        self.default_combo = Dropdown(_("Select an application"), _("No application"))
        self.default_combo.set_hexpand(False)
        self.default_combo.set_valign(Gtk.Align.CENTER)
        self.default_combo.set_size_request(self.DEFAULT_COMBO_WIDTH, -1)   # largura fixa: não oscila
        row.pack_end(self.default_combo, False, False, 0)
        default_label = Gtk.Label(label=_("Initial Option"), xalign=0)
        default_label.set_valign(Gtk.Align.CENTER)
        default_label.set_margin_end(UI_GAP_S)
        row.pack_end(default_label, False, False, 0)
        self.apps_section.pack_start(row, False, False, 0)
        self.view.row_actions = (*self.action_buttons, self.default_combo)
        self.view.row_entry = self.action_buttons[1]        # Editar: o primeiro que age sobre a linha
        # Pelo atalho (X, Delete) pergunta antes: até a beta.15, X na tabela voltava ao Launcher.
        self.view.on_edit, self.view.on_remove = lambda: self.edit_app(), lambda: self.remove_app_asking()


    @staticmethod
    def _hidden_fields(app):
        return {**unknown_application_fields(app), **{key: list(app.get(key) or []) for key in ("shortcut_keys", "shortcut_buttons")},
                "tab": str(app.get("tab") or "")}

    def _app_details(self, index):
        """O que o diálogo do iniciador precisa saber além de nome, comando e argumentos."""
        row = self.store[index]
        return {
            "icon": row[3], "autostart_on_connect": row[4],
            "autostart_devices": row[6].split("\n") if row[6] else [],
            **row[7], "other_shortcuts": self.app_shortcut_rows(skip=index),
        }

    def selected_index(self):
        return self.view.selected_index()

    def refresh_combo(self):
        old = self.data.get("default_application")
        self.default_combo.remove_all()
        active = -1
        for index, row in enumerate(self.store):
            self.default_combo.append_text(row[0])
            if row[0] == old:
                active = index
        if len(self.store):
            self.default_combo.set_active(active if active >= 0 else 0)
        self.refresh_category_counts()

    def _apply_app_dialog_values(self, index, result):
        if not result or not result["name"] or not result["command"]:
            return False
        # A confirmação por aplicativo saiu da tela e não vale mais; o valor já gravado é só preservado.
        stored_confirmation = False if index is None else self.store[index][5]
        row = [result["name"], result["command"], result["arguments"], result["icon"],
               bool(result["autostart_on_connect"]), stored_confirmation,
               "\n".join(app_autostart_devices(result)),
               {**({} if index is None else self.store[index][7]), **self._hidden_fields(result)}]
        if index is None:
            self.store.append(row)
        else:
            for column, value in enumerate(row):
                self.store[index][column] = value
        self.refresh_combo()
        return True

    def add_app(self, *_args):
        result = self.app_dialog(details={"other_shortcuts": self.app_shortcut_rows()})
        if self._apply_app_dialog_values(None, result):
            self.status.set_text(_("Launcher entry added."))

    def edit_app(self, *_args):
        index = self.selected_index()
        if index is None:
            return
        details = self._app_details(index)
        result = self.app_dialog(tuple(self.store[index][:3]), details)
        if self._apply_app_dialog_values(index, result):
            self.status.set_text(_("Launcher entry updated."))

    def open_initial_app_editor(self):
        index = self.initial_edit_index
        if index is None or not (0 <= index < len(self.store)):
            self.win.destroy()
            return GLib.SOURCE_REMOVE
        unsaved = False
        while True:
            details = self._app_details(index)
            result = self.app_dialog(tuple(self.store[index][:3]), details, direct=True, unsaved=unsaved)
            if not self._apply_app_dialog_values(index, result) or self.persist_changes():
                break
            # A janela fecharia junto com o aviso: volta ao editor com o que foi digitado.
            self.warn_not_saved()
            unsaved = True
        self.win.destroy()
        return GLib.SOURCE_REMOVE

    def confirm_remove_app(self, name):
        """Pergunta antes de tirar o aplicativo pelo atalho. Cancelar é o padrão."""
        response = MessageDialog(
            self.win, _("Remove “{name}” from the application list?").format(name=name),
            _("The change is saved when you choose Open Launcher or Exit."),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Remove"), Gtk.ResponseType.OK)),
            self._track_navigation_window, Gtk.MessageType.QUESTION).ask()
        return response == Gtk.ResponseType.OK

    def remove_app_asking(self):
        index = self.selected_index()
        if index is None:
            return
        if self.confirm_remove_app(self.store[index][0]):
            self.remove_app()
        else:
            self.status.set_text(_("Removal canceled."))

    def remove_app(self, *_args):
        index = self.selected_index()
        if index is not None:
            was_default = self.store[index][0] == self.data.get("default_application")
            del self.store[index]
            if was_default and len(self.store):
                self.data["default_application"] = self.store[0][0]
            self.refresh_combo()
            self.status.set_text(_("Launcher entry removed. Use Open Launcher or Exit to save."))
        else:
            self.status.set_text(_("Select a launcher entry in the list to remove."))
