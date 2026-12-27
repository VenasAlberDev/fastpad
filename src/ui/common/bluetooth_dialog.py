"""Janela provisória de gerenciamento Bluetooth sobre `ui/components/` (1.1.0).

Consumidor puro do `BluetoothService`: não contém código D-Bus, leitura de sysfs nem regras de
classificação, e não conhece `Editor` nem `ControllerDialog` (integrações de foco, teclado e
legenda entram por callbacks opcionais). Pode ser substituída pela interface definitiva do Hub
pós-1.0 sem alterar nenhuma linha de `src/devices/`.
"""
from __future__ import annotations

from typing import Callable

from devices.bluetooth.rules import (
    BatteryInfo,
    BluetoothDevice,
    BluetoothError,
    BluetoothSnapshot,
    DeviceFilter,
    DeviceKind,
    PairingRequest,
)
from devices.bluetooth.service import BluetoothService
from i18n import _
from system.system_setup import BLUETOOTH, FIX
from ui.common.dialogs import UI_GAP_M, UI_GAP_S, UI_GAP_XS
from ui.common.setup_dialog import SetupNotice
from ui.components.button import Button
from ui.components.component import on_focus_moved
from system.sounds import PLAYER
from ui.components.dialog import Dialog, MessageDialog, _present_now
from ui.components.dropdown import Dropdown
from ui.components.switch import Switch
from ui.components.table import Column, Table
from ui.components.text_field import TextField
from ui.gtk import Gtk, Pango

FILTER_CHOICES: tuple[tuple[DeviceFilter, Callable[[], str]], ...] = (
    ("peripherals", lambda: _("Controllers and audio")),
    ("gamepads", lambda: _("Controllers only")),
    ("audio", lambda: _("Audio only")),
    ("all_named", lambda: _("All named devices")),
    ("all", lambda: _("All devices")),
)


def format_device_kind(kind: DeviceKind) -> str:
    if kind == "gamepad":
        return _("Controller")
    if kind == "audio":
        return _("Audio")
    if kind == "keyboard":
        return _("Keyboard")
    if kind == "mouse":
        return _("Mouse")
    return _("Other")


def format_battery(battery: BatteryInfo | None) -> str:
    if battery is None:
        return "—"
    if battery.charging:
        return f"{battery.percent}% ⚡"
    return f"{battery.percent}%"


def format_device_state(device: BluetoothDevice) -> str:
    if device.busy_action == "pairing":
        return _("Pairing…")
    if device.busy_action == "connecting":
        return _("Connecting…")
    if device.busy_action == "disconnecting":
        return _("Disconnecting…")
    if device.busy_action == "removing":
        return _("Forgetting…")
    if device.connected:
        return _("Connected")
    if device.paired:
        return _("Paired")
    return _("Available")


def format_bluetooth_error(error: BluetoothError) -> str:
    code = error.code
    if code == "SERVICE_UNAVAILABLE":
        return _("Bluetooth service unavailable. Make sure BlueZ is installed and running.")
    if code == "NO_ADAPTER":
        return _("No Bluetooth adapter was found on this computer.")
    if code == "ADAPTER_OFF":
        return _("Bluetooth is turned off. Enable Bluetooth first.")
    if code == "RFKILL_HARD_BLOCKED":
        return _("Bluetooth is blocked by a physical switch or BIOS setting (rfkill).")
    if code == "PERMISSION_DENIED":
        return _("Authentication was canceled or denied.")
    if code == "AUTH_FAILED":
        return _("Pairing was rejected or the code was incorrect.")
    if code == "TIMEOUT":
        return _("The device did not respond in time. Make sure it is in pairing mode and nearby.")
    if code == "BUSY":
        return _("An operation is already in progress. Wait a moment.")
    if code == "SSP_NOT_RESTORED":
        return _("The fix was turned off, but the adapter did not go back to the default. Restart the computer.")
    return _("Could not complete the Bluetooth operation.")


class BluetoothDialog(Dialog):
    """Diálogo de busca, pareamento e conexão de controles, fones e periféricos Bluetooth."""

    FILTER_DROPDOWN_WIDTH = 220

    def __init__(
        self,
        parent,
        service: BluetoothService,
        *,
        track: Callable[[Gtk.Window], object] | None = None,
        on_key_press: Callable[..., bool] | None = None,
        open_keyboard: Callable[[TextField, Gtk.Window], None] | None = None,
        on_hint_change: Callable[[], object] | None = None,
        owns_service: bool = True,
        setup_reason: Callable[[str], str | None] = lambda _item: None,
        open_setup: Callable[[str, Gtk.Window], None] | None = None,
    ):
        super().__init__(
            parent,
            _("Bluetooth"),
            (820, 600),
            ((_("Close"), Gtk.ResponseType.CLOSE),),
            track=track,
        )
        self._service = service
        self._track = track
        self._on_key_press = on_key_press
        self._open_keyboard = open_keyboard
        self._on_hint_change = on_hint_change
        self._owns_service = owns_service
        self._setup_reason = setup_reason
        self._open_setup = open_setup
        self._syncing_ui = False
        self._filter_mode: DeviceFilter = "peripherals"
        self._devices_by_address: dict[str, BluetoothDevice] = {}
        self._last_error_seen: BluetoothError | None = None
        self._service_problem = ""             # a frase sobre o serviço ou o adaptador que está na tela
        self._pending_ssp_target: bool | None = None
        self._pairing_dialog: Dialog | None = None
        self._pairing_code_label: Gtk.Label | None = None
        self._active_pairing_id: int | None = None
        self._closing_pairing_programmatically = False
        self._confirm_forget_dialog: MessageDialog | None = None

        if on_key_press is not None:
            self.connect("key-press-event", on_key_press)

        box = self.get_content_area()
        self.bluez_notice = SetupNotice(lambda *_: self._install(BLUETOOTH))
        box.pack_start(self.bluez_notice, False, False, 0)
        self._build_top_bar(box)
        self._build_table(box)
        self._build_action_bar(box)
        self._sync_setup()

        self._unsubscribe = self._service.subscribe(self._apply_snapshot)
        self.connect("destroy", self._on_destroy)
        initial = self._service.start()
        self._apply_snapshot(initial)

    def _build_top_bar(self, box: Gtk.Box) -> None:
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
        self.power_check = Switch(
            _("Bluetooth enabled"),
            active=False,
            on_toggle=self._on_power_toggled,
            tooltip=_("Turns the Bluetooth adapter on or off"),
        )
        self.scan_button = Button(
            _("Scan"),
            self._on_scan_clicked,
            size=(155, 44),
            tooltip=_("Searches for nearby Bluetooth devices in pairing mode"),
        )
        top.pack_start(self.power_check, False, False, 0)
        top.pack_start(self.scan_button, False, False, 0)

        self.filter_dropdown = Dropdown(on_select=self._on_filter_selected)
        self.filter_dropdown.set_hexpand(False)
        self.filter_dropdown.set_valign(Gtk.Align.CENTER)
        self.filter_dropdown.set_size_request(self.FILTER_DROPDOWN_WIDTH, -1)
        for _mode, label_fn in FILTER_CHOICES:
            self.filter_dropdown.append_text(label_fn())
        self.filter_dropdown.set_active(0)

        show_label = Gtk.Label(label=_("Show"), xalign=0)
        show_label.set_valign(Gtk.Align.CENTER)
        show_label.set_margin_end(UI_GAP_XS)
        top.pack_end(self.filter_dropdown, False, False, 0)
        top.pack_end(show_label, False, False, 0)
        box.pack_start(top, False, False, 0)

    def _build_table(self, box: Gtk.Box) -> None:
        # Nome, Tipo, Bateria, Estado, Endereço MAC (vazio na linha de espaço reservado)
        self.device_store = Gtk.ListStore(str, str, str, str, str)
        self.table = Table(
            self.device_store,
            (
                Column(_("Device"), 0),
                Column(_("Type"), 1, 125),
                Column(_("Battery"), 2, 105),
                Column(_("State"), 3, 150),
            ),
            on_confirm=self._on_row_confirmed,
            search=False,
            min_height=200,
            max_height=280,
        )
        self.table.remove_kind = "forget"
        self.table.on_remove = self._on_forget_clicked
        self.table.can_remove = self._can_forget_row
        box.pack_start(self.table.scroller, True, True, 0)
        box.pack_start(self.table.hint, False, False, 0)
        if self._on_hint_change is not None:
            on_focus_moved(self, lambda _focus: self._on_hint_change())
            self.table.get_selection().connect("changed", lambda *_: self._on_hint_change())

    def _build_action_bar(self, box: Gtk.Box) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
        self.connect_button = Button(
            _("Connect / Pair"),
            self._on_connect_clicked,
            size=(180, 46),
            tooltip=_("Pairs (if needed) and connects the selected device"),
        )
        self.disconnect_button = Button(
            _("Disconnect"),
            self._on_disconnect_clicked,
            size=(150, 46),
            tooltip=_("Disconnects the selected device without forgetting it"),
        )
        self.forget_button = Button(
            _("Forget"),
            self._on_forget_clicked,
            size=(140, 46),
            tooltip=_("Removes the pairing of a disconnected device"),
        )
        actions.pack_start(self.connect_button, False, False, 0)
        actions.pack_start(self.disconnect_button, False, False, 0)
        actions.pack_start(self.forget_button, False, False, 0)
        self.auto_reconnect_switch = Switch(
            _("Automatic reconnection"),
            active=False,
            on_toggle=self._on_auto_reconnect_toggled,
            on_refused=self._on_auto_reconnect_refused,
            tooltip=_("Lets the selected paired device reconnect by itself when it is turned on"),
        )
        actions.pack_start(self.auto_reconnect_switch, True, True, 0)
        self.table.get_selection().connect("changed", lambda *_args: self._sync_auto_reconnect())
        self.table.row_actions = (
            self.connect_button,
            self.disconnect_button,
            self.forget_button,
            self.auto_reconnect_switch,
        )
        box.pack_start(actions, False, False, 0)

        self.ssp_switch = Switch(
            _("Fix for the reconnection problem (PSM 17, BlueZ issue #2380)"),
            active=False,
            on_toggle=self._on_ssp_toggled,
            tooltip=_(
                "Disables Bluetooth Simple Pairing (SSP) outside discovery so controllers "
                "affected by the BlueZ PSM 17 bug can reconnect via the PS/Home button"
            ),
        )
        box.pack_start(self.ssp_switch, False, False, 0)
        self.ssp_notice = SetupNotice(lambda *_: self._install(FIX))
        box.pack_start(self.ssp_notice, False, False, 0)

        self.status_label = Gtk.Label(label="", xalign=0)
        self.status_label.set_line_wrap(True)
        self.status_label.set_ellipsize(Pango.EllipsizeMode.END)
        box.pack_start(self.status_label, False, False, 0)

    # --- o que falta no sistema (AppImage e instalação manual) ----------------------------------------
    def _sync_setup(self) -> None:
        """Sem o BlueZ, a janela inteira fica apagada; sem o serviço da correção, só a chave dela."""
        bluez, fix = self._setup_reason(BLUETOOTH), self._setup_reason(FIX)
        self.bluez_notice.show_reason(bluez)
        # Um aviso por vez: a correção também precisa do BlueZ.
        self.ssp_notice.show_reason(None if bluez else fix)
        for widget in (self.power_check, self.scan_button, self.filter_dropdown, self.table, *self.table.row_actions):
            widget.set_sensitive(bluez is None)
        self._sync_ssp_switch()

    def _sync_ssp_switch(self) -> None:
        """Ligada por outra versão do FastPad, a correção ainda pode ser desligada daqui; ligar pede o serviço em dia."""
        self.ssp_switch.set_sensitive(self._setup_reason(BLUETOOTH) is None and (
            self._setup_reason(FIX) is None or self._service.snapshot.ssp_workaround_enabled))

    def _install(self, item: str) -> None:
        self._open_setup(item, self)
        self._sync_setup()
        self._service.retry()
        self._service.refresh_ssp_workaround()

    def focus_initial(self) -> None:
        """Posiciona o foco inicial: na tabela se houver dispositivos, senão na chave de energia."""
        if self.bluez_notice.get_visible():
            self.bluez_notice.button.grab_focus()
        elif any(row[4] for row in self.device_store):
            self.table.grab_focus()
            self.table.set_cursor(Gtk.TreePath.new_from_indices([0]))
        else:
            self.power_check.grab_focus()

    # --- sincronização de snapshot -> tela ---------------------------------------------------------
    def _empty_message(self, snapshot: BluetoothSnapshot) -> str:
        if not snapshot.available:
            return _("Bluetooth service unavailable")
        if snapshot.adapter is None:
            return _("No Bluetooth adapter found")
        if not snapshot.adapter.powered:
            return _("Turn on Bluetooth to see or scan for devices")
        if snapshot.adapter.discovering:
            return _("Scanning for devices…")
        return _("No devices in this view — use Scan to search")

    def _apply_snapshot(self, snapshot: BluetoothSnapshot) -> None:
        self._syncing_ui = True
        try:
            powered = bool(snapshot.adapter and snapshot.adapter.powered)
            discovering = bool(snapshot.adapter and snapshot.adapter.discovering)
            # Durante uma troca, a chave fica parada no estado real; só se move quando a troca termina.
            if self.power_check.get_active() != powered:
                self.power_check.set_active(powered)
            scan_label = _("Stop scan") if discovering else _("Scan")
            if self.scan_button.get_label() != scan_label:
                self.scan_button.set_label(scan_label)
            if self.ssp_switch.get_active() != snapshot.ssp_workaround_enabled:
                self.ssp_switch.set_active(snapshot.ssp_workaround_enabled)
            self.power_check.set_busy(snapshot.power_busy)
            self.ssp_switch.set_busy(snapshot.ssp_workaround_busy)
            self._sync_ssp_switch()

            filtered = self._service.devices(self._filter_mode)
            self._devices_by_address = {d.address: d for d in filtered}
            self._sync_table_rows(snapshot, filtered)
            self._sync_auto_reconnect()
            self._sync_error_status(snapshot)
            self._sync_ssp_status(snapshot)
            self._sync_pairing_dialog(snapshot.pairing_request)
        finally:
            self._syncing_ui = False
        if self._on_hint_change is not None:
            self._on_hint_change()

    def _sync_table_rows(
        self, snapshot: BluetoothSnapshot, devices: tuple[BluetoothDevice, ...]
    ) -> None:
        if not devices:
            placeholder = self._empty_message(snapshot)
            if len(self.device_store) == 1 and not self.device_store[0][4]:
                self.device_store[0][0] = placeholder
                return
            self.device_store.clear()
            self.device_store.append([placeholder, "", "", "", ""])
            return

        new_rows = [
            [
                d.name,
                format_device_kind(d.kind),
                format_battery(d.battery),
                format_device_state(d),
                d.address,
            ]
            for d in devices
        ]
        current_addrs = [row[4] for row in self.device_store]
        new_addrs = [row[4] for row in new_rows]
        if current_addrs == new_addrs:
            for idx, values in enumerate(new_rows):
                row = self.device_store[idx]
                for col, val in enumerate(values):
                    if row[col] != val:
                        row[col] = val
            return

        prev_idx = self.table.selected_index()
        prev_addr = (
            self.device_store[prev_idx][4]
            if (prev_idx is not None and prev_idx < len(self.device_store))
            else ""
        )
        had_table_focus = self.get_focus() is self.table
        self.device_store.clear()
        for values in new_rows:
            self.device_store.append(values)

        target_idx = None
        if prev_addr:
            for idx, addr in enumerate(new_addrs):
                if addr == prev_addr:
                    target_idx = idx
                    break
        if target_idx is None and had_table_focus and new_rows:
            target_idx = min(prev_idx or 0, len(new_rows) - 1)
        if target_idx is not None:
            self.table.set_cursor(Gtk.TreePath.new_from_indices([target_idx]))

    def _sync_auto_reconnect(self) -> None:
        """A chave mostra o dispositivo selecionado; sem um pareado, só desbota, sem se mover (e continua alcançável)."""
        dev = self._selected_device()
        usable = dev is not None and dev.paired
        syncing, self._syncing_ui = self._syncing_ui, True
        try:
            self.auto_reconnect_switch.set_available(usable)
            if usable:
                self.auto_reconnect_switch.set_active(dev.trusted)
        finally:
            self._syncing_ui = syncing

    def _sync_error_status(self, snapshot: BluetoothSnapshot) -> None:
        if snapshot.last_error is not None and snapshot.last_error != self._last_error_seen:
            self._last_error_seen = snapshot.last_error
            self.status_label.set_text(format_bluetooth_error(snapshot.last_error))
            if self.get_mapped():           # um erro que já existia ao abrir a janela não é de uma ação da pessoa
                PLAYER.play("error")
        elif snapshot.last_error is None:
            self._last_error_seen = None
            problem = ""
            if not snapshot.available:
                problem = _("Bluetooth service unavailable. Make sure BlueZ is installed and running.")
            elif snapshot.adapter is None:
                problem = _("No Bluetooth adapter was found on this computer.")
            if problem or (self._service_problem and self.status_label.get_text() == self._service_problem):
                self.status_label.set_text(problem)         # vazio: o serviço ou o adaptador chegou depois
            self._service_problem = problem

    def _sync_ssp_status(self, snapshot: BluetoothSnapshot) -> None:
        if self._pending_ssp_target is None:
            return
        if snapshot.ssp_workaround_busy:
            self.status_label.set_text(_("Waiting for administrator authentication…"))
            return
        want = self._pending_ssp_target
        self._pending_ssp_target = None
        if snapshot.last_error is None and snapshot.ssp_workaround_enabled == want:
            self.status_label.set_text(
                _("Controller reconnection fix enabled.")
                if want
                else _("Controller reconnection fix disabled.")
            )

    # --- ações da barra superior e da tabela -------------------------------------------------------
    def _begin_action(self) -> None:
        """Limpa o aviso anterior. Sem esquecer o erro, repetir a ação que falha igual não mostraria nada."""
        self.status_label.set_text("")
        self._last_error_seen = None
        self._service.clear_error()

    def _on_power_toggled(self, button: Switch) -> None:
        if self._syncing_ui:
            return
        want_on = button.get_active()
        self._begin_action()
        self._service.set_powered(want_on)
        snap = self._service.snapshot
        actual = bool(snap.adapter and snap.adapter.powered)
        if snap.last_error is not None and actual != want_on:
            self._syncing_ui = True
            try:
                button.set_active(actual)
            finally:
                self._syncing_ui = False

    def _on_auto_reconnect_toggled(self, switch: Switch) -> None:
        if self._syncing_ui:
            return
        dev = self._selected_device()
        if dev is None:
            return
        self._begin_action()
        self._service.set_auto_reconnect(dev.address, switch.get_active())

    def _on_auto_reconnect_refused(self, _switch: Switch) -> None:
        dev = self._selected_device()
        self.status_label.set_text(
            _("Select a device in the list.") if dev is None
            else _("“{name}” is not paired.").format(name=dev.name))

    def _on_ssp_toggled(self, switch: Switch) -> None:
        if self._syncing_ui:
            return
        snap = self._service.snapshot
        if snap.ssp_workaround_busy:
            self._syncing_ui = True
            try:
                switch.set_active(snap.ssp_workaround_enabled)
            finally:
                self._syncing_ui = False
            self.status_label.set_text(_("An operation is already in progress. Wait a moment."))
            return
        want = switch.get_active()
        self._pending_ssp_target = want
        self._begin_action()
        self._service.set_ssp_workaround(want)

    def _on_scan_clicked(self, *_args) -> None:
        snap = self._service.snapshot
        self._begin_action()
        if snap.adapter is not None and snap.adapter.discovering:
            self._service.stop_discovery()
        else:
            self._service.start_discovery()

    def _on_filter_selected(self, index: int) -> None:
        if 0 <= index < len(FILTER_CHOICES):
            self._filter_mode = FILTER_CHOICES[index][0]
            self.status_label.set_text("")
            self._apply_snapshot(self._service.snapshot)

    def _selected_device(self) -> BluetoothDevice | None:
        idx = self.table.selected_index()
        if idx is None or idx >= len(self.device_store):
            return None
        addr = self.device_store[idx][4]
        return self._devices_by_address.get(addr) if addr else None

    def _can_forget_row(self, row_index: int) -> bool:
        if row_index < 0 or row_index >= len(self.device_store):
            return False
        addr = self.device_store[row_index][4]
        dev = self._devices_by_address.get(addr) if addr else None
        return bool(dev and dev.paired and not dev.connected and dev.busy_action is None)

    def _on_row_confirmed(self, row_index: int) -> None:
        if row_index < 0 or row_index >= len(self.device_store):
            return
        addr = self.device_store[row_index][4]
        dev = self._devices_by_address.get(addr) if addr else None
        if dev is None:
            return
        if dev.busy_action is not None:
            self.status_label.set_text(_("An operation is already in progress. Wait a moment."))
            return
        if dev.connected:
            # Proteção contra esbarrão no botão A: nunca derruba o próprio controle conectado.
            self.status_label.set_text(
                _("“{name}” is already connected. Use Disconnect to end the connection.").format(
                    name=dev.name
                )
            )
            return
        self._begin_action()
        if dev.paired:
            self._service.connect(dev.address)
        else:
            self._service.pair_and_connect(dev.address)

    def _on_connect_clicked(self, *_args) -> None:
        dev = self._selected_device()
        if dev is None:
            self.status_label.set_text(_("Select a device in the list."))
            return
        if dev.busy_action is not None:
            self.status_label.set_text(_("An operation is already in progress. Wait a moment."))
            return
        if dev.connected:
            self.status_label.set_text(
                _("“{name}” is already connected. Use Disconnect to end the connection.").format(
                    name=dev.name
                )
            )
            return
        self._begin_action()
        if dev.paired:
            self._service.connect(dev.address)
        else:
            self._service.pair_and_connect(dev.address)

    def _on_disconnect_clicked(self, *_args) -> None:
        dev = self._selected_device()
        if dev is None:
            self.status_label.set_text(_("Select a device in the list."))
            return
        if not dev.connected:
            self.status_label.set_text(_("“{name}” is not connected.").format(name=dev.name))
            return
        self._begin_action()
        self._service.disconnect(dev.address)

    def _on_forget_clicked(self, *_args) -> None:
        dev = self._selected_device()
        if dev is None:
            self.status_label.set_text(_("Select a device in the list."))
            return
        if not dev.paired:
            self.status_label.set_text(_("“{name}” is not paired.").format(name=dev.name))
            return
        if dev.connected:
            self.status_label.set_text(
                _("“{name}” is connected. Disconnect it before forgetting.").format(name=dev.name)
            )
            return
        if not self._confirm_forget(dev.name):
            self.status_label.set_text(_("Forget canceled."))
            return
        self._begin_action()
        self._service.remove_device(dev.address)

    def _confirm_forget(self, name: str) -> bool:
        self._confirm_forget_dialog = MessageDialog(
            self,
            _("Forget “{name}”?").format(name=name),
            _(
                "The device will be removed from the Bluetooth adapter and will need to be paired "
                "again to reconnect."
            ),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Forget"), Gtk.ResponseType.OK)),
            track=self._track,
            kind=Gtk.MessageType.QUESTION,
        )
        if self._on_key_press is not None:
            self._confirm_forget_dialog.connect("key-press-event", self._on_key_press)
        response = self._confirm_forget_dialog.ask()
        self._confirm_forget_dialog = None
        return response == Gtk.ResponseType.OK

    # --- subdiálogos dos 3 modos de PairingRequest -------------------------------------------------
    def _close_pairing_dialog_programmatically(self) -> None:
        dlg, self._pairing_dialog = self._pairing_dialog, None
        self._pairing_code_label = None
        self._active_pairing_id = None
        if dlg is not None:
            self._closing_pairing_programmatically = True
            try:
                dlg.destroy()
            finally:
                self._closing_pairing_programmatically = False

    def _sync_pairing_dialog(self, request: PairingRequest | None) -> None:
        if request is None:
            self._close_pairing_dialog_programmatically()
            return
        if self._active_pairing_id == request.request_id and self._pairing_dialog is not None:
            if request.mode == "display_only" and self._pairing_code_label is not None:
                self._pairing_code_label.set_text(request.code)
            return

        self._close_pairing_dialog_programmatically()
        self._active_pairing_id = request.request_id
        if request.mode == "display_only":
            self._open_display_only_dialog(request)
        elif request.mode == "confirm":
            self._open_confirm_pairing_dialog(request)
        else:
            self._open_input_secret_dialog(request)

    def _present_subdialog(self, dlg: Dialog, focus_widget: Gtk.Widget) -> None:
        if self._on_key_press is not None:
            dlg.connect("key-press-event", self._on_key_press)
        dlg.show_all()
        focus_widget.grab_focus()
        _present_now(dlg)

    def _open_display_only_dialog(self, request: PairingRequest) -> None:
        dlg = Dialog(
            self,
            _("Bluetooth pairing"),
            (480, 220),
            ((_("Cancel"), Gtk.ResponseType.CANCEL),),
            track=self._track,
        )
        area = dlg.get_content_area()
        prompt = Gtk.Label(
            label=_("Type this code on “{name}” and press Enter:").format(name=request.device_name),
            xalign=0,
        )
        prompt.set_line_wrap(True)
        code_label = Gtk.Label(label=request.code, xalign=0.5)
        code_label.get_style_context().add_class("settings-title")
        area.pack_start(prompt, False, False, 0)
        area.pack_start(code_label, True, True, UI_GAP_M)

        def _on_response(_dialog, _response_id):
            if self._closing_pairing_programmatically:
                return
            self._pairing_dialog = None
            self._pairing_code_label = None
            self._active_pairing_id = None
            dlg.destroy()
            self._service.respond_pairing(request.request_id, accepted=False)

        dlg.connect("response", _on_response)
        self._pairing_dialog = dlg
        self._pairing_code_label = code_label
        self._present_subdialog(dlg, dlg.buttons[0])

    def _open_confirm_pairing_dialog(self, request: PairingRequest) -> None:
        dlg = Dialog(
            self,
            _("Confirm Bluetooth pairing"),
            (480, 220),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Confirm"), Gtk.ResponseType.OK)),
            track=self._track,
        )
        area = dlg.get_content_area()
        if request.code:
            text = _("Does “{name}” show the code {code}?").format(
                name=request.device_name, code=request.code
            )
        else:
            text = _("Allow pairing with “{name}”?").format(name=request.device_name)
        prompt = Gtk.Label(label=text, xalign=0)
        prompt.set_line_wrap(True)
        area.pack_start(prompt, True, True, 0)

        def _on_response(_dialog, response_id):
            if self._closing_pairing_programmatically:
                return
            accepted = response_id == Gtk.ResponseType.OK
            self._pairing_dialog = None
            self._active_pairing_id = None
            dlg.destroy()
            self._service.respond_pairing(request.request_id, accepted=accepted)

        dlg.connect("response", _on_response)
        self._pairing_dialog = dlg
        self._present_subdialog(dlg, dlg.buttons[1])

    def _open_input_secret_dialog(self, request: PairingRequest) -> None:
        dlg = Dialog(
            self,
            _("Bluetooth pairing code"),
            (500, 250),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Pair"), Gtk.ResponseType.OK)),
            track=self._track,
        )
        area = dlg.get_content_area()
        if request.secret_kind == "passkey":
            text = _("Enter the 6-digit passkey for “{name}”:").format(name=request.device_name)
        else:
            text = _("Enter the PIN code for “{name}” (often 0000 or 1234):").format(
                name=request.device_name
            )
        prompt = Gtk.Label(label=text, xalign=0)
        prompt.set_line_wrap(True)

        def _confirm_entry(field: TextField) -> None:
            if self._open_keyboard is not None:
                self._open_keyboard(field, dlg)
            elif field.get_text().strip():
                dlg.response(Gtk.ResponseType.OK)

        entry = TextField("", _("Code"), on_confirm=_confirm_entry)
        dlg.secret_entry = entry
        area.pack_start(prompt, False, False, 0)
        area.pack_start(entry, False, False, 0)

        def _on_response(_dialog, response_id):
            if self._closing_pairing_programmatically:
                return
            secret = entry.get_text().strip()
            accepted = response_id == Gtk.ResponseType.OK and bool(secret)
            self._pairing_dialog = None
            self._active_pairing_id = None
            dlg.destroy()
            self._service.respond_pairing(request.request_id, accepted=accepted, secret=secret)

        dlg.connect("response", _on_response)
        self._pairing_dialog = dlg
        self._present_subdialog(dlg, entry)

    def _on_destroy(self, *_args) -> None:
        self._close_pairing_dialog_programmatically()
        if self._confirm_forget_dialog is not None:
            try:
                self._confirm_forget_dialog.destroy()
            except Exception:
                pass
            self._confirm_forget_dialog = None
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        if self._owns_service:
            self._service.close()
