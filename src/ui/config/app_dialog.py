"""Diálogo de um iniciador: nome, comando, ícone e início automático por controle."""
from __future__ import annotations

import logging
from pathlib import Path

from config.schema import app_autostart_devices
from devices import catalog as device_catalog
from i18n import _
from system import x11_windows
from system.app_icons import AppIconFinder
from ui.common.dialogs import UI_GAP_M, UI_GAP_XS
from ui.common.installed_programs import read_installed_programs
from ui.components.button import Button
from ui.components.check_option import CheckOption
from ui.components.dialog import Dialog, MessageDialog
from ui.components.dropdown import Dropdown
from ui.components.table import Column, Table
from ui.components.text_field import TextField
from ui.config.icon_picker import IconPicker
from ui.gtk import Gdk, GdkPixbuf, GLib, Gtk

LOG = logging.getLogger("fastpad.config")


class AppDialogMixin:
    def _update_icon_preview(self, image, icon_path, app_name="", command=""):
        """Resolve the same icon source/order used by the Launcher cards."""
        try:
            if icon_path and Path(icon_path).is_file():
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_path, 88, 88, True)
                image.set_from_pixbuf(pixbuf)
                image.set_pixel_size(78)
                return
        except Exception:
            pass

        selected_icon, icon_names = self.icon_finder.find(app_name, command)
        theme = Gtk.IconTheme.get_default()
        for icon_name in icon_names:
            try:
                if theme.has_icon(icon_name):
                    pixbuf = theme.load_icon(icon_name, 96, Gtk.IconLookupFlags.FORCE_SIZE)
                    if pixbuf is not None:
                        image.set_from_pixbuf(pixbuf)
                        image.set_pixel_size(78)
                        return
            except Exception:
                continue
        if selected_icon is not None:
            try:
                image.set_from_gicon(selected_icon, Gtk.IconSize.DIALOG)
                image.set_pixel_size(78)
                return
            except Exception:
                pass
        fallback = "application-x-executable"
        if not theme.has_icon(fallback):
            fallback = "application-x-executable-symbolic"
        image.set_from_icon_name(fallback, Gtk.IconSize.DIALOG)
        image.set_pixel_size(78)

    def choose_app_icon(self, _button, parent, image, path_state):
        picker = IconPicker(parent, path_state[0])
        self._track_navigation_window(picker)
        picker.connect("key-press-event", self.on_keyboard_key)
        picker.show_all()
        if picker.run() == Gtk.ResponseType.ACCEPT:
            path_state[0] = picker.selected
            fields = parent.app_dialog_parts["fields"]
            self._update_icon_preview(image, path_state[0], fields[0].get_text(), fields[1].get_text())
        picker.destroy()

    @staticmethod
    def bring_to_front(window):
        """Traz a janela para a frente e a ativa (o gerenciador ignora present() de quem não tem foco)."""
        try:
            gdk_window = window.get_window()
            stamp = Gdk.CURRENT_TIME
            try:
                from gi.repository import GdkX11
                if isinstance(gdk_window, GdkX11.X11Window):
                    stamp = GdkX11.x11_get_server_time(gdk_window)
            except Exception:
                pass
            window.present_with_time(stamp)
            xid = None
            try:
                from gi.repository import GdkX11
                xid = GdkX11.X11Window.get_xid(gdk_window)
            except Exception:
                pass
            if xid:
                def activate():
                    x11_windows.request_activation(xid)
                    return False
                GLib.timeout_add(150, activate)
        except Exception:
            LOG.debug("Could not bring the window to the front", exc_info=True)

    AUTOSTART_VISIBLE_ROWS = 3          # acima disso a tabela do diálogo rola por dentro

    def autostart_device_rows(self, selected=()):
        """Linhas da tabela de controles do "Configurar iniciador": (identificador, nome, estado).

        Conhecidos (conectados primeiro, depois por nome), mais os salvos no app que já saíram do catálogo.
        Nomes repetidos ganham o identificador para dar para distinguir.
        """
        known = {}
        try:
            known.update(device_catalog.load_known_devices())
        except Exception:
            LOG.debug("Controller catalog unavailable to the editor", exc_info=True)
        for identifier, record in getattr(self, "known_device_cache", {}).items():
            known.setdefault(identifier, record)
        for item in getattr(self, "connected_device_cache", []):
            known.setdefault(item["id"], {"name": item.get("name", "Controle")})
        connected = {item["id"] for item in getattr(self, "connected_device_cache", [])}
        names = [str(record.get("name") or "Controle") for record in known.values()]
        rows = []
        for identifier, record in sorted(known.items(), key=lambda pair: (
                pair[0] not in connected, str(pair[1].get("name", "")).casefold(), pair[0])):
            name = str(record.get("name") or "Controle")
            if names.count(name) > 1:
                name = f"{name} ({record.get('detail') or device_catalog.fingerprint_detail(identifier)})"
            rows.append((identifier, name, _("Connected") if identifier in connected else _("Disconnected")))
        for identifier in selected:
            if identifier not in known:
                rows.append((identifier,
                             _("Controller {detail}").format(detail=device_catalog.fingerprint_detail(identifier)),
                             _("Removed from the list")))
        return rows

    def refresh_app_dialog_devices(self):
        """Leva ao diálogo aberto o resultado de uma busca de controles: atualiza o estado das linhas e acrescenta os
        controles novos, sem refazer a tabela (o cursor e as marcações ficam). A busca roda numa thread e pode terminar
        depois de o diálogo montar a tabela, como no editor aberto pelo Y do Launcher."""
        dialog = getattr(self, "active_app_dialog", None)
        if not hasattr(dialog, "app_dialog_parts"):     # nenhum, ou outro diálogo (Remapear, captura, modo mouse)
            return
        store = dialog.app_dialog_parts["device_store"]
        rows = self.autostart_device_rows()
        states = {identifier: state for identifier, _name, state in rows}
        for row in store:
            if row[4] and row[3] in states:
                row[2] = states[row[3]]
        present = {row[3] for row in store if row[4]}
        new = [item for item in rows if item[0] not in present]
        if not new:
            return
        if not present:                         # só havia a linha "nenhum controle conhecido"
            store.clear()
        for identifier, name, state in new:
            store.append([False, name, state, identifier, True])
        GLib.idle_add(dialog.app_dialog_parts["device_view"].fit_height)

    def build_app_dialog(self, values=None, details=None, direct=False):
        """Monta (sem executar) o diálogo "Configurar iniciador"."""
        values = list(values or ("", "", ""))
        details = dict(details or {})
        self.icon_finder = AppIconFinder(read_installed_programs)      # um por diálogo: vê programas novos
        dialog = Dialog(
            None if direct else self.win, _("Configure launcher entry"), (760, 680),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Save"), Gtk.ResponseType.OK)),
            track=self._track_navigation_window)
        cancel_button, save_button = dialog.buttons
        box = dialog.get_content_area()

        icon_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_M)
        icon_image = Gtk.Image()
        icon_path = [str(details.get("icon", "") or "")]
        self._update_icon_preview(icon_image, icon_path[0])
        icon_button = Button(
            on_click=lambda button: self.choose_app_icon(button, dialog, icon_image, icon_path),
            style="app-icon-pick", size=(112, 112), tooltip=_("Select icon"))
        icon_button.add(icon_image)
        icon_row.pack_start(icon_button, False, False, 0)
        box.pack_start(icon_row, False, False, 0)

        fields = []
        labels = (_("Display name"), _("Executable or command"), _("Arguments (optional)"))
        for index, label in enumerate(labels):
            # rótulo + campo formam um grupo (UI_GAP_XS); os grupos se separam por UI_GAP_M
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
            group.pack_start(Gtk.Label(label=label, xalign=0), False, False, 0)
            entry = TextField(
                values[index] if index < len(values) else "", _("Application name") if index == 0 else label,
                lambda field: self.open_virtual_keyboard(field, dialog))
            group.pack_start(entry, False, False, 0)
            if index == 0:          # ao lado do ícone: sobra altura para os atalhos, no fim do diálogo
                group.set_valign(Gtk.Align.CENTER)
                icon_row.pack_start(group, True, True, 0)
            else:
                box.pack_start(group, False, False, 0)
            fields.append(entry)

        category_choice = self.build_category_choice(details)
        if category_choice.items:
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
            group.set_valign(Gtk.Align.CENTER)
            group.pack_start(Gtk.Label(label=_("Category"), xalign=0), False, False, 0)
            group.pack_start(category_choice, False, False, 0)
            group.set_hexpand(False)            # o rótulo da lista se expande: o espaço é do nome
            icon_row.pack_end(group, False, False, 0)

        self._update_icon_preview(icon_image, icon_path[0], fields[0].get_text(), fields[1].get_text())
        def refresh_auto_icon(_entry):
            if not icon_path[0] or not Path(icon_path[0]).is_file():
                self._update_icon_preview(icon_image, "", fields[0].get_text(), fields[1].get_text())
        fields[0].connect("changed", refresh_auto_icon)
        fields[1].connect("changed", refresh_auto_icon)

        options_title = Gtk.Label(label=_("Behavior of this launcher entry"), xalign=0)
        options_title.get_style_context().add_class("settings-title")
        box.pack_start(options_title, False, False, 0)
        # 0.11.4: os controles específicos vêm PRIMEIRO, rótulo em cima e largura igual à dos campos.
        # 0.13.1: numa tabela (como "Controles conhecidos", simplificada): dá para marcar mais de um.
        saved_on = bool(details.get("autostart_on_connect", False))
        saved_devices = app_autostart_devices(details) if saved_on else []
        autostart = CheckOption(_("Launch when any controller is connected"), saved_on and not saved_devices)
        device_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
        device_label = Gtk.Label(label=_("Launch automatically when connected"), xalign=0)
        device_group.pack_start(device_label, False, False, 0)
        # marcado, nome, estado, identificador, pode marcar
        device_store = Gtk.ListStore(bool, str, str, str, bool)
        for identifier, name, state in self.autostart_device_rows(saved_devices):
            device_store.append([identifier in saved_devices, name, state, identifier, True])
        if len(device_store) == 0:
            device_store.append([False, _("No known controller: connect a controller"), "", "", False])

        def on_selection_changed():
            specific = any(row[0] for row in device_store)
            if specific:
                autostart.set_active(False)
            autostart.set_sensitive(not specific)

        def toggle_row(index):
            row = device_store[index]
            if row[4]:
                row[0] = not row[0]
                on_selection_changed()
        device_view = Table(
            device_store,
            (Column(_("Launch"), 0, 78, check=True, visible_index=4), Column(_("Controller"), 1),
             Column(_("State"), 2, 170)),
            on_confirm=toggle_row, row_padding=8, search=False, max_rows=self.AUTOSTART_VISIBLE_ROWS)
        device_view.scroller.set_shadow_type(Gtk.ShadowType.IN)
        on_selection_changed()

        def selected_devices():
            checked = [row[3] for row in device_store if row[0]]
            return ([item for item in saved_devices if item in checked]
                    + [item for item in checked if item not in saved_devices])

        device_group.pack_start(device_view.scroller, False, False, 0)
        box.pack_start(device_group, False, False, 0)
        box.pack_start(autostart, False, False, 0)

        shortcuts_box, shortcut_draft, shortcut_widgets = self.build_app_shortcuts(details)
        box.pack_start(shortcuts_box, False, False, 0)

        dialog.app_dialog_parts = {
            "fields": fields, "icon_path": icon_path, "autostart": autostart, "device_label": device_label,
            "device_view": device_view, "device_store": device_store, "device_scroll": device_view.scroller,
            "selected_devices": selected_devices,
            "shortcuts": shortcut_draft, "category": category_choice,
            "widgets": [icon_button, *fields, *([category_choice] if category_choice.items else ()), device_view, autostart,
                        *shortcut_widgets, cancel_button, save_button],
        }
        # O ícone ocupa as duas linhas, à esquerda; do comando, para cima leva ao nome.
        dialog.navigation_links = {(fields[1], "up"): fields[0]}
        return dialog

    def build_category_choice(self, details):
        """A categoria do menu rápido em que o aplicativo aparece. Sem itens quando nenhuma foi criada."""
        choice = Dropdown()
        choice.set_size_request(190, 48)
        categories = self.category_choices()
        for _identifier, title in categories:
            choice.append_text(title)
        if categories:
            identifiers = [identifier for identifier, _title in categories]
            chosen = details.get("tab")
            choice.set_active(identifiers.index(chosen) if chosen in identifiers else 0)
        return choice

    def app_dialog(self, values=None, details=None, direct=False, unsaved=False):
        """Mostra o editor e devolve o que salvar, ou None. `unsaved`: `values` e `details` já são mudança por gravar."""
        dialog = self.build_app_dialog(values, details, direct)
        parts = dialog.app_dialog_parts
        fields, icon_path = parts["fields"], parts["icon_path"]
        self.active_app_dialog = dialog
        self.app_shortcut_draft = parts["shortcuts"]
        dialog.connect("key-press-event", self.on_keyboard_key)
        if direct:
            # 0.11.1: aberto a partir do Launcher (outro processo, "keep above"): a janela nasce atrás.
            dialog.set_keep_above(True)

        categories = self.category_choices()

        def current():
            devices = parts["selected_devices"]()
            chosen = parts["category"].get_active()
            name, command, arguments = (entry.get_text().strip() for entry in fields)
            return {
                "name": name, "command": command, "arguments": arguments, "icon": icon_path[0],
                # qualquer controle OU controles específicos (as duas opções são exclusivas na tela)
                "autostart_on_connect": parts["autostart"].get_active() or bool(devices),
                "autostart_devices": devices,
                "shortcut_keys": parts["shortcuts"]["keys"], "shortcut_buttons": parts["shortcuts"]["buttons"],
                "tab": categories[chosen][0] if chosen >= 0 else "",
            }
        self.watch_unsaved(dialog, current, unsaved)
        dialog.show_all()
        fields[0].grab_focus()
        if direct:
            self.bring_to_front(dialog)
        returned = None
        while returned is None and dialog.run() == Gtk.ResponseType.OK:
            missing = next((field for field in fields[:2] if not field.get_text().strip()), None)
            if missing is None:
                returned = current()
            else:
                MessageDialog(dialog, _("Fill in the display name and the command."),
                              track=self._track_navigation_window).ask()
                missing.grab_focus()
        dialog.destroy()
        self.app_shortcut_draft = None
        self.active_app_dialog = None
        return returned
