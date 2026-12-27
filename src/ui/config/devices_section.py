"""Seção dos controles conhecidos: lista, atualização por eventos e quais abrem o Launcher."""
from __future__ import annotations

import logging
import threading

from config.schema import app_autostart_devices
from devices import catalog as device_catalog
from devices.bluetooth.service import BluetoothService
from devices.hotplug import HotplugWatcher
from devices.identity import scan_connected_gamepads
from i18n import _
from launcher.rules import PROFILE_KEYS
from ui.common import timers
from ui.common.bluetooth_dialog import BluetoothDialog
from ui.common.dialogs import UI_GAP_S
from ui.components.button import Button
from ui.components.dialog import MessageDialog
from ui.components.section import Section
from ui.components.table import Column, Table
from ui.gtk import GLib, Gtk

LOG = logging.getLogger("fastpad.config")

RECONCILE_SECONDS = 60   # reconciliação lenta da lista de controles (rede de segurança)


class DevicesSectionMixin:
    DEVICE_TABLE_MIN_HEIGHT = 115
    DEVICE_TABLE_MAX_HEIGHT = 300   # ~5 controles; acima disso a tabela rola internamente

    def _build_devices_section(self, root):
        """Controles conhecidos e quais abrem o Launcher ao conectar."""
        self.device_section = Section(self.DEVICE_TITLE_ANY)
        self.device_title = self.device_section.title
        self.device_title.set_line_wrap(True)   # título longo não pode impor largura mínima à janela
        self.device_store = Gtk.ListStore(bool, str, str, str)
        self.device_view = Table(
            self.device_store,
            (Column(_("Open"), 0, 62, check=True), Column(_("Controller"), 1), Column(_("Identifier"), 2, 210),
             Column(_("State"), 3, 130)),
            on_confirm=self.toggle_autolaunch_device,
            min_height=self.DEVICE_TABLE_MIN_HEIGHT, max_height=self.DEVICE_TABLE_MAX_HEIGHT)
        self.autolaunch_column = self.device_view.get_column(0)
        self._forward_wheel_to_page(self.device_view, self.device_view.scroller)
        self.device_section.pack_start(self.device_view.scroller, True, True, 0)
        self.device_section.pack_start(self.device_view.hint, False, False, 0)
        # Esquecer um controle conhecido (só desconectados; pede confirmação).
        device_actions = Gtk.Box(spacing=UI_GAP_S)
        self.remove_device_button = Button(
            _("Remove"), self.remove_selected_device, size=(150, 48),
            tooltip=_("Removes the selected controller from the list (disconnected only)"))
        self.bluetooth_button = Button(
            _("Bluetooth…"), self.open_bluetooth_dialog, size=(160, 48),
            tooltip=_("Pair and connect Bluetooth controllers and audio devices"))
        device_actions.pack_start(self.remove_device_button, False, False, 0)
        device_actions.pack_start(self.bluetooth_button, False, False, 0)
        self.device_view.row_actions = (self.remove_device_button,)
        self.device_view.on_remove = lambda: self.remove_selected_device()
        self.device_view.can_remove = lambda row: bool(self.device_store[row][2]) and \
            self.device_store[row][3] != _("Connected")
        self.device_section.pack_start(device_actions, False, False, 0)
        root.pack_start(self.device_section, False, False, 0)
        self.on_any_controller_toggled(self.any)
        # A lista é atualizada por eventos udev (conexão/desconexão); não há botão
        # de atualizar. A varredura inicial encontra os controles já conectados.
        self.refresh_device_list()
        self.start_device_hotplug()

    def start_device_hotplug(self):
        """Atualiza a lista por eventos udev; sem pyudev usa varredura periódica de reserva."""
        self.hotplug = HotplugWatcher(
            on_change=self.on_device_hotplug,
            call_soon=GLib.idle_add,
            set_timer=GLib.timeout_add,
            cancel_timer=timers.cancel,
            known_nodes=lambda: [
                node for item in self.connected_device_cache for node in item.get("nodes", ())
            ],
        )
        self.hotplug_active = self.hotplug.start()
        if self.hotplug_active:
            # 0.12.0: rede de segurança contra eventos udev perdidos (só mexe na tela se algo divergir)
            self.device_reconcile_source = GLib.timeout_add_seconds(RECONCILE_SECONDS, self.reconcile_device_list)
        else:
            LOG.warning(
                "HOTPLUG no udev monitor (pyudev missing or failed): using a 3 s periodic scan "
                "as fallback. Install python3-pyudev for immediate detection."
            )
            self.device_refresh_source = GLib.timeout_add_seconds(3, self.refresh_device_list)

    def on_device_hotplug(self, reason):
        LOG.info("HOTPLUG input devices changed (%s); updating the list", reason)
        self.refresh_device_list()
        return GLib.SOURCE_REMOVE

    def reconcile_device_list(self, *_args):
        """Varredura lenta: compara os controles presentes com os da lista e atualiza só se divergirem."""
        if self.device_store is None or self.device_scan_shutdown:
            return GLib.SOURCE_REMOVE

        def reconcile_worker():
            try:
                connected = scan_connected_gamepads()
            except Exception:
                LOG.exception("Controller list reconciliation failed")
                return
            GLib.idle_add(self._apply_reconciliation, connected)
        threading.Thread(target=reconcile_worker, name="gamepad-reconcile", daemon=True).start()
        return GLib.SOURCE_CONTINUE

    def _apply_reconciliation(self, connected):
        if self.device_scan_shutdown or self.device_scan_pending:
            return GLib.SOURCE_REMOVE          # uma varredura completa já está a caminho
        def signature(items):
            return {(item.get("id"), item.get("name")) for item in items}
        if signature(connected) != signature(self.connected_device_cache):
            LOG.info("HOTPLUG reconciliation: the list differed from the controllers present (lost udev event?)")
            self.refresh_device_list()
        return GLib.SOURCE_REMOVE

    def refresh_device_list(self, *_args):
        """Scan gamepads off the GTK thread so focus and window actions stay responsive."""
        if self.device_store is None or self.device_scan_shutdown:
            return GLib.SOURCE_REMOVE
        with self.device_scan_lock:
            if self.device_scan_pending:
                # Um evento chegou durante a varredura: repetir ao terminar, nunca descartar.
                self.device_scan_rescan = True
                return GLib.SOURCE_CONTINUE
            self.device_scan_pending = True

        def scan_worker():
            try:
                connected = scan_connected_gamepads()
                # Todo controle detectado vira "conhecido", marcado para abrir ou não.
                saved = [
                    {"id": item["id"], "name": item.get("name", "Controle")}
                    for item in self.data.get("autolaunch_devices", []) if isinstance(item, dict)
                ]
                device_catalog.record_devices([*saved, *connected])
                self.known_device_cache = device_catalog.load_known_devices()
                GLib.idle_add(self._apply_device_scan_result, connected)
            except Exception:
                LOG.exception("Failed to update the controller list")
                GLib.idle_add(self._finish_device_scan)
        threading.Thread(target=scan_worker, name="gamepad-device-scan", daemon=True).start()
        return GLib.SOURCE_CONTINUE

    def _finish_device_scan(self):
        with self.device_scan_lock:
            self.device_scan_pending = False
            rescan, self.device_scan_rescan = self.device_scan_rescan, False
        if rescan and not self.device_scan_shutdown:
            self.refresh_device_list()
        return GLib.SOURCE_REMOVE

    def _apply_device_scan_result(self, connected):
        if self.device_scan_shutdown or self.device_store is None:
            return self._finish_device_scan()
        self._rebuild_device_table(connected)
        if self.nav_reader is not None:
            self.nav_reader.adopt(connected)
        return self._finish_device_scan()

    def _rebuild_device_table(self, connected):
        """Reconstrói a tabela: catálogo + salvos para abrir + conectados agora (sem duplicar)."""
        self.connected_device_cache = connected
        selected = {row[2]: (row[0], row[1]) for row in self.device_store}
        for item in self.data.get("autolaunch_devices", []):
            selected.setdefault(item["id"], (True, item.get("name", "Controle")))
        connected_ids = {item["id"] for item in connected}
        # Catálogo persistente + salvos para abrir + conectados agora (sem duplicar).
        available = {}
        for identifier, record in self.known_device_cache.items():
            available[identifier] = {
                "id": identifier, "name": record.get("name", "Controle"),
                "detail": record.get("detail") or device_catalog.fingerprint_detail(identifier),
            }
        for item in self.data.get("autolaunch_devices", []):
            available.setdefault(item["id"], {
                "id": item["id"], "name": item.get("name", "Controle"),
                "detail": device_catalog.fingerprint_detail(item["id"]),
            })
        for item in connected:
            available[item["id"]] = item
        previous_selection = self.selected_device_index()
        previous_id = self.device_store[previous_selection][2] if previous_selection is not None else None
        self.device_store.clear()
        for identifier, item in sorted(
            available.items(),
            key=lambda pair: (pair[0] not in connected_ids, pair[1]["name"].casefold(), pair[0])
        ):
            previous = selected.get(identifier, (False, item["name"]))
            state = _("Connected") if identifier in connected_ids else _("Disconnected")
            self.device_store.append([bool(previous[0]), item["name"], identifier, state])
        # Atenção: bool(Gtk.ListStore) é sempre True; é preciso comparar o tamanho.
        if len(self.device_store) == 0:
            self.device_store.append([False, _("No controller found"), "", _("Connect a controller")])
        elif previous_id is not None:
            for index, row in enumerate(self.device_store):
                if row[2] == previous_id:
                    self.device_view.get_selection().select_path(Gtk.TreePath.new_from_indices([index]))
                    break
        # O TreeView só valida a altura das linhas em um idle de prioridade maior que o padrão.
        GLib.idle_add(self.device_view.fit_height)
        self.refresh_app_dialog_devices()

    # --- remover (esquecer) um controle conhecido ----------------------------------------------
    def confirm_remove_device(self, name):
        """Pergunta antes de apagar. Cancelar é o padrão (ação destrutiva)."""
        self.confirm_remove_dialog = MessageDialog(
            self.win, _("Remove “{name}” from the controller list?").format(name=name),
            _("The controller will be forgotten, along with the button mapping saved for it. "
              "If it is connected again, it returns to the list as a new controller."),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Remove"), Gtk.ResponseType.OK)),
            self._track_navigation_window, Gtk.MessageType.QUESTION)
        response = self.confirm_remove_dialog.ask()
        self.confirm_remove_dialog = None
        return response == Gtk.ResponseType.OK

    def remove_selected_device(self, *_args):
        index = self.selected_device_index()
        if index is None:
            self.status.set_text(_("Select a controller in the list to remove."))
            return
        _checked, name, identifier, state = self.device_store[index]
        if not identifier:
            self.status.set_text(_("There is no controller to remove."))
            return
        if state == _("Connected"):
            self.status.set_text(_("“{name}” is connected. Disconnect it to remove it from the list.").format(name=name))
            return
        if not self.confirm_remove_device(name):
            self.status.set_text(_("Removal canceled."))
            return
        self.forget_device(identifier, name)

    def forget_device(self, identifier, name=""):
        """Apaga o controle do catálogo, de `autolaunch_devices`, dos perfis de botões e do início automático
        dos apps (já no disco)."""
        removed = device_catalog.forget_device(identifier)
        self.known_device_cache.pop(identifier, None)
        self._drop_device(self.data, identifier)
        self._drop_device_from_app_rows(identifier)
        saved = self._update_store(lambda data: self._drop_device(data, identifier))
        if saved:       # senão a remoção fica como mudança pendente e vai na próxima gravação
            self._drop_device(self.saved_data, identifier)
        self._rebuild_device_table(self.connected_device_cache)
        LOG.info("Controller removed from the list: %s (%s) catalog=%s", name or "controller", identifier, removed)
        if saved:
            self.status.set_text(_("“{name}” was removed from the list.").format(name=name or "Controle"))

    @staticmethod
    def _drop_device(data, identifier):
        data["autolaunch_devices"] = [
            item for item in data.get("autolaunch_devices", [])
            if not (isinstance(item, dict) and item.get("id") == identifier)
        ]
        for key in PROFILE_KEYS:
            profiles = data.get(key)
            if isinstance(profiles, dict):
                profiles.pop(identifier, None)
        for app in data.get("applications", []):
            # Um controle esquecido também sai do início automático dos apps. Se era o único controle do
            # app, o início automático é desligado: sem controles específicos ele valeria para os da lista
            # "Abrir" (ou para qualquer controle), o que o usuário nunca pediu.
            targets = app_autostart_devices(app)
            if identifier not in targets:
                continue
            remaining = [item for item in targets if item != identifier]
            app["autostart_devices"] = remaining
            if not remaining:
                app["autostart_on_connect"] = False

    def _drop_device_from_app_rows(self, identifier):
        """O mesmo que `_drop_device` faz nos apps, nas linhas da tabela de aplicativos: é dela que a próxima
        gravação tira os apps, e o editor do iniciador mostra os controles marcados (coluna 6) e o início
        automático (coluna 4)."""
        for row in self.store:
            targets = [item for item in str(row[6] or "").split("\n") if item]
            if identifier not in targets:
                continue
            remaining = [item for item in targets if item != identifier]
            row[6] = "\n".join(remaining)
            if not remaining:
                row[4] = False

    def selected_device_index(self):
        if self.device_view is None:
            return None
        return self.device_view.selected_index()

    DEVICE_TITLE_ANY = _("Known controllers")
    DEVICE_TITLE_LIST = _("Open the Launcher when these devices are connected")

    def on_any_controller_toggled(self, button):
        """0.11.0: com "qualquer controle" a coluna "Abrir" não filtra nada, então some."""
        any_controller = button.get_active()
        column = getattr(self, "autolaunch_column", None)
        if column is not None:
            column.set_visible(not any_controller)
        title = getattr(self, "device_title", None)
        if title is not None:
            title.set_text(self.DEVICE_TITLE_ANY if any_controller else self.DEVICE_TITLE_LIST)

    def toggle_autolaunch_device(self, index):
        """Marca ou desmarca o controle da linha. Com "qualquer controle" ligado, a lista não filtra nada."""
        row = self.device_store[index]
        if not self.any.get_active() and row[2]:
            row[0] = not row[0]

    # --- janela Bluetooth ----------------------------------------------------------------------
    def build_bluetooth_dialog(self, service=None, *, direct=False, owns_service=True):
        """Monta (sem executar) a janela de Bluetooth com serviço ligado ao laço GLib."""
        if service is None:
            service = BluetoothService(
                call_soon=GLib.idle_add,
                set_timer=GLib.timeout_add,
                cancel_timer=timers.cancel,
                external_glib_loop=True,
            )
        return BluetoothDialog(
            None if direct else self.win,
            service,
            track=self._track_navigation_window,
            on_key_press=self.on_keyboard_key,
            open_keyboard=self.open_virtual_keyboard,
            on_hint_change=lambda: GLib.idle_add(self.update_table_hint),
            owns_service=owns_service,
            setup_reason=self.setup_reason,
            open_setup=lambda item, dialog: self.open_system_setup(only=(item,), parent=dialog),
        )

    def open_bluetooth_dialog(self, *_args, direct=False, service=None):
        dialog = self.build_bluetooth_dialog(service=service, direct=direct)
        self.active_bluetooth_dialog = dialog
        if direct:
            dialog.set_keep_above(True)
        dialog.show_all()
        dialog.focus_initial()
        if direct:
            self.bring_to_front(dialog)
        dialog.run()
        dialog.destroy()
        self.active_bluetooth_dialog = None
        if not direct and not self.device_scan_shutdown:
            self.refresh_device_list()

    def open_initial_bluetooth(self):
        self.open_bluetooth_dialog(direct=True)
        self.win.destroy()
        return GLib.SOURCE_REMOVE
