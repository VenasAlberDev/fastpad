"""Tela Remapear: desenho, listas de funções e o rascunho, só gravado ao salvar."""
from __future__ import annotations

import logging

from config.schema import DEFAULT_BUTTON_MAPPING, normalize_button_mapping
from config.store import STORE
from devices.identity import ecodes
from i18n import _
from input import keyboard as keyboard_mapping
from input.gamepad import normalize_pad_combo
from system.system_setup import SHORTCUT
from ui.common.button_labels import BUTTON_FUNCTIONS
from ui.common.dialogs import UI_GAP_M, UI_GAP_S
from ui.components.button import Button, ToggleButton
from ui.components.dialog import Dialog, MessageDialog
from ui.drawing.gamepad import CONTROLLER_ART, CONTROLLER_SVG, draw_xbox_controller
from ui.drawing.keyboard import draw_keyboard
from ui.gtk import GLib, Gtk, Pango

LOG = logging.getLogger("fastpad.config")


class RemapDialogMixin:
    REMAP_HINT = _("Select a function to capture a button or key.")

    # função da grade "Botões e ações" -> (linha do controle, linha do teclado) no Remapear
    REMAP_FOCUS_ROWS = {
        "dpad_up": ("dpad_up", "up"), "dpad_down": ("dpad_down", "down"),
        "dpad_left": ("dpad_left", "left"), "dpad_right": ("dpad_right", "right"),
        "confirm": ("confirm", "confirm"), "back": ("back", "back"), "close": ("close", "close"),
        "edit": ("edit", "edit"), "select": ("select", "settings"),
        "launcher_shortcut": ("home", keyboard_mapping.GLOBAL_ACTION),
    }

    def current_hotkey(self):
        """O atalho global salvo, no formato do rascunho: código, nome GDK e combinação (se houver)."""
        return {"code": int(self.launcher_hotkey_code), "name": self.launcher_hotkey_name,
                "combo": list(self.launcher_hotkey_combo)}

    @staticmethod
    def hotkey_text(spec):
        if not spec.get("code") and not spec.get("combo"):
            return _("NOT SET")
        return keyboard_mapping.hotkey_label(spec.get("code"), spec.get("name"), ecodes, spec.get("combo"))

    def _draw_gamepad(self, area, cr):
        """Desenha o controle (estilo Xbox); realça a função que está sendo remapeada."""
        draw_xbox_controller(
            cr, area.get_allocated_width(), area.get_allocated_height(),
            getattr(self, "remap_highlight", None), getattr(self, "remap_draft", None),
        )
        return False

    def _draw_keyboard(self, area, cr):
        draft = dict(getattr(self, "keyboard_draft", self.keyboard_mapping))
        hotkey = getattr(self, "hotkey_draft", None) or self.current_hotkey()
        # Combinação: o rótulo vai no "chip"; nenhuma tecla do desenho é marcada como atalho global.
        draft[keyboard_mapping.GLOBAL_ACTION] = (
            "" if keyboard_mapping.is_real_combo(hotkey.get("combo")) else hotkey.get("name", ""))
        draw_keyboard(
            cr, area.get_allocated_width(), area.get_allocated_height(), draft,
            getattr(self, "keyboard_highlight", None),
            self.hotkey_text(hotkey) if hotkey["code"] or hotkey["combo"] else "",
        )
        return False

    def set_remap_highlight(self, function_key):
        self.remap_highlight = function_key
        drawing = getattr(self, "remap_drawing", None)
        if drawing is not None:
            drawing.queue_draw()

    def set_keyboard_highlight(self, action):
        self.keyboard_highlight = action
        drawing = getattr(self, "keyboard_drawing", None)
        if drawing is not None:
            drawing.queue_draw()

    def _reset_remap_defaults(self, *_args):
        """Restaura só a página visível; a outra fica como está."""
        self.pending_button_capture = None
        if self.remap_page == "gamepad":
            self.remap_draft = dict(DEFAULT_BUTTON_MAPPING)
            self.pad_combo_draft = []
            for key, button in self.remap_capture_buttons.items():
                button.set_label(self._pad_row_text(key))
            self.remap_status.set_text(_("Controller defaults restored. Save to apply."))
            return
        self.keyboard_draft = dict(keyboard_mapping.DEFAULT_KEYBOARD_MAPPING)
        for action, button in self.keyboard_capture_buttons.items():
            if action in self.keyboard_draft:
                button.set_label(keyboard_mapping.key_label(self.keyboard_draft[action]))
        self.hotkey_draft = {"code": STORE.defaults()["launcher_hotkey_code"], "name": "", "combo": []}
        self._refresh_global_hotkey_button()
        drawing = getattr(self, "keyboard_drawing", None)
        if drawing is not None:
            drawing.queue_draw()
        self.remap_status.set_text(_("Keyboard defaults restored. Save to apply."))

    def _remap_list(self, rows, on_click, store, first_label_width=None):
        """Lista rolável "função | botão/tecla" (mesmo recuo/espaçamento nas duas páginas)."""
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(240)
        grid = Gtk.Grid(column_spacing=UI_GAP_M, row_spacing=UI_GAP_S)
        grid.set_border_width(UI_GAP_M)       # o conteúdo não encosta na borda da lista
        grid.set_hexpand(True)
        for row, (key, label, text) in enumerate(rows):
            name = Gtk.Label(label=label, xalign=0)
            name.set_hexpand(True)
            button = Button(text, lambda _b, k=key: on_click(k), size=(240, 42))
            store[key] = button
            grid.attach(name, 0, row, 1, 1)
            grid.attach(button, 1, row, 1, 1)
        scroll.add(grid)
        return scroll

    def build_remap_dialog(self, page=None):
        """Monta (sem executar) o Remapear: alternador Teclado/Controle; abre no modo em uso."""
        self.remap_draft = dict(self.button_mapping)
        self.pad_combo_draft = list(self.launcher_pad_combo)
        self.keyboard_draft = dict(self.keyboard_mapping)
        self.remap_highlight = None
        self.keyboard_highlight = None
        dialog = Dialog(
            self.win, _("Remap"), (820, 900),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Save"), Gtk.ResponseType.OK)),
            track=self._track_navigation_window)
        cancel_button, save_button = dialog.buttons
        self.remap_dialog_widget = dialog
        content = dialog.get_content_area()

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_M)
        self.remap_title = Gtk.Label(label="", xalign=0)
        self.remap_title.get_style_context().add_class("settings-title")
        self.remap_title.set_hexpand(True)
        self.remap_title.set_ellipsize(Pango.EllipsizeMode.END)
        top.pack_start(self.remap_title, True, True, 0)
        switch = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        switch.get_style_context().add_class("linked")
        # ToggleButtons com exclusividade manual (o RadioButton não marcava o 1º botão ao abrir).
        keyboard_button = ToggleButton(_("Keyboard"), size=(120, 42))
        gamepad_button = ToggleButton(_("Controller"), size=(120, 42))
        for button in (keyboard_button, gamepad_button):
            switch.pack_start(button, False, False, 0)
        self.remap_switch_buttons = {"keyboard": keyboard_button, "gamepad": gamepad_button}
        top.pack_end(switch, False, False, 0)
        content.pack_start(top, False, False, 0)

        stack = Gtk.Stack()
        stack.set_transition_type(Gtk.StackTransitionType.NONE)
        stack.set_homogeneous(False)
        self.remap_stack = stack
        # --- página do CONTROLE
        gamepad_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        drawing = Gtk.DrawingArea()
        drawing.set_size_request(540, 400)
        drawing.set_halign(Gtk.Align.CENTER)
        drawing.connect("draw", self._draw_gamepad)
        if CONTROLLER_ART is None:
            LOG.error("Controller drawing missing or invalid: %s. The Remap window opens without it", CONTROLLER_SVG)
        self.remap_drawing = drawing
        gamepad_page.pack_start(drawing, False, False, 0)
        self.remap_capture_buttons = {}
        gamepad_rows = [(key, label, self._pad_row_text(key)) for key, label in BUTTON_FUNCTIONS]
        gamepad_page.pack_start(
            self._remap_list(gamepad_rows, self._begin_button_capture, self.remap_capture_buttons), True, True, 0)
        stack.add_named(gamepad_page, "gamepad")
        # --- página do TECLADO
        keyboard_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        kb_drawing = Gtk.DrawingArea()
        kb_drawing.set_size_request(640, 310)
        kb_drawing.set_halign(Gtk.Align.CENTER)
        kb_drawing.connect("draw", self._draw_keyboard)
        self.keyboard_drawing = kb_drawing
        keyboard_page.pack_start(kb_drawing, False, False, 0)
        self.keyboard_capture_buttons = {}
        self.hotkey_draft = self.current_hotkey()
        keyboard_rows = [
            (action, label, keyboard_mapping.key_label(self.keyboard_draft[action]))
            for action, label in keyboard_mapping.keyboard_actions()
        ]
        keyboard_rows.append((
            keyboard_mapping.GLOBAL_ACTION, _("Global shortcut (opens the Launcher)"),
            self.hotkey_text(self.current_hotkey()),
        ))
        keyboard_page.pack_start(
            self._remap_list(keyboard_rows, self._on_keyboard_row_clicked, self.keyboard_capture_buttons), True, True, 0)
        self.remap_shortcut_notice = self.setup_notice(SHORTCUT, lambda: dialog)
        keyboard_page.pack_start(self.remap_shortcut_notice, False, False, 0)
        self.refresh_remap_setup()
        stack.add_named(keyboard_page, "keyboard")
        content.pack_start(stack, True, True, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_M)
        reset_button = Button(_("Restore defaults"), self._reset_remap_defaults)
        footer.pack_start(reset_button, False, False, 0)
        self.remap_status = Gtk.Label(label=self.REMAP_HINT, xalign=0)
        self.remap_status.set_ellipsize(Pango.EllipsizeMode.END)
        footer.pack_start(self.remap_status, True, True, 0)
        content.pack_start(footer, False, False, 0)

        dialog.remap_extra = {"reset": reset_button, "cancel": cancel_button, "save": save_button}
        for name, button in self.remap_switch_buttons.items():
            button.connect("toggled", self._on_remap_page_toggled, name)
        keyboard_page.show_all()
        gamepad_page.show_all()
        self.remap_page = None
        self._show_remap_page(page or ("keyboard" if self.keyboard_mouse_active else "gamepad"))
        return dialog

    def refresh_remap_setup(self):
        """O atalho global do teclado, apagado e com o motivo enquanto falta a permissão."""
        button = self.keyboard_capture_buttons.get(keyboard_mapping.GLOBAL_ACTION)
        if button is not None:
            reason = self.setup_reason(SHORTCUT)
            button.set_sensitive(reason is None)
            self.remap_shortcut_notice.show_reason(reason)

    def _show_remap_page(self, page):
        if page not in ("keyboard", "gamepad") or page == self.remap_page:
            return
        self.remap_page = page
        self.remap_stack.set_visible_child_name(page)
        self._remap_switching = True
        try:
            for name, button in self.remap_switch_buttons.items():
                button.set_active(name == page)
        finally:
            self._remap_switching = False
        device_name = (self.nav_reader.name if self.nav_reader is not None else None) or _("No active controller")
        self.remap_title.set_text(_("Keyboard") if page == "keyboard" else _("Controller: {name}").format(name=device_name))

    def _on_remap_page_toggled(self, button, name):
        if getattr(self, "_remap_switching", False):
            return
        self._remap_switching = True
        try:
            if button.get_active():
                for other_name, other in self.remap_switch_buttons.items():
                    if other is not button:
                        other.set_active(False)
            else:
                button.set_active(True)       # um dos dois sempre fica marcado
                return
        finally:
            self._remap_switching = False
        self._show_remap_page(name)

    def prepare_remap_dialog(self, focus_function=None):
        """Monta e mostra o Remapear (sem executar o laço). `focus_function` é uma chave da grade."""
        dialog = self.build_remap_dialog()
        self.watch_unsaved(dialog, lambda: (self.remap_draft, self.pad_combo_draft, self.keyboard_draft, self.hotkey_draft))
        self.active_remap_dialog = dialog
        self.active_app_dialog = dialog
        dialog.connect("key-press-event", self.on_keyboard_key)
        dialog.show_all()
        pad_key, keyboard_key = self.REMAP_FOCUS_ROWS.get(focus_function, ("confirm", "confirm"))
        listing = self.keyboard_capture_buttons if self.remap_page == "keyboard" else self.remap_capture_buttons
        listing.get(keyboard_key if self.remap_page == "keyboard" else pad_key, listing["confirm"]).grab_focus()
        return dialog

    def _auto_capture(self, focus_function):
        """Abre a captura da função clicada na grade (botão do controle ou tecla, conforme a página)."""
        if self.active_remap_dialog is None or self.capture_dialog is not None \
                or getattr(self, "keyboard_capture_dialog", None) is not None:
            return GLib.SOURCE_REMOVE
        pad_key, keyboard_key = self.REMAP_FOCUS_ROWS.get(focus_function, (None, None))
        if self.remap_page == "keyboard":
            if keyboard_key:
                self._on_keyboard_row_clicked(keyboard_key)
        elif pad_key:
            self._begin_button_capture(pad_key)
        return GLib.SOURCE_REMOVE

    def open_remap_dialog(self, *_args, focus_function=None):
        """Abre o Remapear. Com `focus_function` (clique num botão da grade) já abre a captura dessa ação."""
        dialog = self.prepare_remap_dialog(focus_function)
        if focus_function in self.REMAP_FOCUS_ROWS:
            GLib.timeout_add(120, self._auto_capture, focus_function)
        response = dialog.run()
        self.pending_button_capture = None
        self.active_app_dialog = None
        self.active_remap_dialog = None
        self.remap_capture_buttons = {}
        self.keyboard_capture_buttons = {}
        self.remap_drawing = None
        self.keyboard_drawing = None
        if response == Gtk.ResponseType.OK:
            self.commit_remap_draft()
        dialog.destroy()

    def commit_remap_draft(self):
        """Valida e grava os dois mapeamentos (controle e teclado). Retorna True se gravou."""
        values = list(self.remap_draft.values())
        if len(values) != len(set(values)):
            MessageDialog(self.win, _("Each function needs a different button."),
                          track=self._track_navigation_window).ask()
            return False
        hotkey = keyboard_mapping.normalize_combo(self.hotkey_draft.get("combo")) or (
            [self.hotkey_draft["code"]] if self.hotkey_draft["code"] else [])
        conflict = (self.global_buttons_conflict(self.remap_draft, normalize_pad_combo(self.pad_combo_draft))
                    or self.global_keys_conflict(hotkey))
        if conflict:
            MessageDialog(self.win, conflict, _("Nothing was saved. Change one of the two shortcuts and try again."),
                          track=self._track_navigation_window).ask()
            return False
        self.button_mapping = normalize_button_mapping(self.remap_draft)
        self.keyboard_mapping = keyboard_mapping.normalize_keyboard_mapping(self.keyboard_draft)
        draft_combo = keyboard_mapping.normalize_combo(self.hotkey_draft.get("combo"))
        self.launcher_hotkey_code = int(self.hotkey_draft["code"])
        self.launcher_hotkey_name = str(self.hotkey_draft["name"] or "")
        self.launcher_hotkey_combo = draft_combo
        self.launcher_pad_combo = normalize_pad_combo(self.pad_combo_draft)
        data = self.collect_config()
        if self.device_fingerprint:
            profiles = dict(data.get("button_mappings", {}))
            profiles[self.device_fingerprint] = dict(self.button_mapping)
            data["button_mappings"] = profiles
        else:
            data["button_mapping"] = dict(self.button_mapping)
        # Se não gravar, os mapas ficam como mudança pendente e vão na próxima gravação.
        self.data.update({key: data[key] for key in ("button_mapping", "button_mappings")})
        if not self._save(data):
            return False
        self.status.set_text(
            _("Mappings saved (keyboard and controller).") if self.device_fingerprint
            else _("Mappings saved (keyboard and default controller mapping).")
        )
        # As legendas seguem o modo de entrada atual.
        self.update_button_action_labels()
        return True
