"""Seção "Modo mouse": a combinação que o liga, as velocidades e a função de cada botão."""
from __future__ import annotations

from i18n import _
from input import app_shortcuts, keyboard as keyboard_mapping
from input.mouse import (
    ASSIGNABLE, BACK, CLOSE_WINDOW, DEFAULT_ACTIONS, FORWARD, HOME, LEFT_CLICK, MAXIMIZE, MAX_SPEED, MIDDLE_CLICK,
    MINIMIZE, MIN_SPEED, NEXT_WINDOW, PREVIOUS_WINDOW, RIGHT_CLICK, TOGGLE_COMBO, Action, actions_to_json, normalize_combo,
    settings_for,
)
from launcher.rules import global_shortcut_home_codes
from ui.common.button_labels import friendly_button_label
from ui.common.dialogs import UI_GAP_M, UI_GAP_S, UI_GAP_XS
from ui.components.button import Button
from ui.components.dialog import Dialog, MessageDialog
from ui.components.dropdown import Dropdown
from ui.components.section import Section
from ui.components.slider import Slider
from ui.components.text_field import TextField
from ui.config.app_shortcuts import MOUSE_COMBO, MOUSE_KEYS
from ui.gtk import Gtk, Pango

# As funções oferecidas, na ordem da lista; as duas últimas pedem um complemento (as teclas ou o comando).
FIXED_ACTIONS = (
    (None, _("None")),
    (Action("button", LEFT_CLICK), _("Left click")),
    (Action("button", RIGHT_CLICK), _("Right click")),
    (Action("button", MIDDLE_CLICK), _("Middle click")),
    (Action("button", BACK), _("Back (mouse button)")),
    (Action("button", FORWARD), _("Forward (mouse button)")),
    (Action("system", MINIMIZE), _("Minimize the window")),
    (Action("system", MAXIMIZE), _("Maximize or restore the window")),
    (Action("system", CLOSE_WINDOW), _("Close the window")),
    (Action("system", NEXT_WINDOW), _("Next window (Alt+Tab)")),
    (Action("system", PREVIOUS_WINDOW), _("Previous window (Alt+Shift+Tab)")),
)
KEYS_INDEX, COMMAND_INDEX = len(FIXED_ACTIONS), len(FIXED_ACTIONS) + 1


class MouseSectionMixin:
    mouse_keys_draft = None         # com a escolha da função aberta: {"keys", "refresh"}

    def _build_mouse_section(self, root):
        self.mouse_buttons_button = Button(_("Button functions"), self.open_mouse_buttons, style="settings-top-action")
        self.mouse_buttons_button.set_halign(Gtk.Align.END)
        self.mouse_section = Section(_("Mouse mode"), corner=self.mouse_buttons_button)
        hint = Gtk.Label(label=_("The left stick moves the pointer and the right stick scrolls, in any program."), xalign=0)
        hint.get_style_context().add_class("help-text")
        hint.set_line_wrap(True)
        self.mouse_section.pack_start(hint, False, False, 0)

        grid = Gtk.Grid(column_spacing=UI_GAP_M, row_spacing=UI_GAP_S)
        self.mouse_combo_button = Button(self.mouse_combo_text(), lambda _button: self._begin_button_capture(MOUSE_COMBO),
                                         size=(240, 42), tooltip=_("Click and hold the new combination on the controller"))
        self.mouse_pointer_speed = self._speed_slider(self.data["mouse_pointer_speed"])
        self.mouse_scroll_speed = self._speed_slider(self.data["mouse_scroll_speed"])
        for row, (text, item) in enumerate((
                (_("Turn on and off"), self.mouse_combo_button), (_("Pointer speed"), self.mouse_pointer_speed),
                (_("Scroll speed"), self.mouse_scroll_speed))):
            grid.attach(Gtk.Label(label=text, xalign=0), 0, row, 1, 1)
            grid.attach(item, 1, row, 1, 1)
        self.mouse_section.pack_start(grid, False, False, 0)
        root.pack_start(self.mouse_section, False, False, 0)

    @staticmethod
    def _speed_slider(value):
        return Slider(value, MIN_SPEED, MAX_SPEED, mark=100, size=(320, -1), tooltip=_("The mark shows the normal speed"))

    def collect_mouse_config(self):
        return {
            "mouse_pad_combo": list(self.mouse_combo),
            "mouse_pointer_speed": self.mouse_pointer_speed.percent,
            "mouse_scroll_speed": self.mouse_scroll_speed.percent,
            "mouse_actions": self.data["mouse_actions"], "mouse_profiles": self.data["mouse_profiles"],
        }

    # --- a combinação -----------------------------------------------------------------------------
    def mouse_combo_text(self):
        return " + ".join(friendly_button_label(code) for code in self.mouse_combo or TOGGLE_COMBO)

    def apply_mouse_combo_capture(self, codes):
        """Usa os botões capturados. Devolve o motivo da recusa ou None."""
        homes = global_shortcut_home_codes(self.button_mapping)
        combo = normalize_combo([HOME if code in homes else code for code in codes])    # o HOME deste controle
        if not combo:
            return _("Use HOME with at least one more button. Release everything and try again.")
        for other, global_homes in self._global_button_sets():
            if app_shortcuts.buttons_clash(combo, other, global_homes):
                return _("These buttons clash with the global shortcut, which opens the Launcher.")
        for name, _keys, buttons in self.app_shortcut_rows():
            if app_shortcuts.buttons_clash(combo, buttons, homes):
                return _("These buttons clash with the shortcut of “{name}” ({buttons}).").format(
                    name=name, buttons=self.app_buttons_text(buttons))
        self.mouse_combo = [] if set(combo) == set(TOGGLE_COMBO) else combo
        self.mouse_combo_button.set_label(self.mouse_combo_text())
        return None

    # --- as funções dos botões --------------------------------------------------------------------
    def mouse_action_text(self, action):
        if action is not None and action.kind == "keys":
            return self.app_keys_text(action.value)
        if action is not None and action.kind == "command":
            return action.value
        return next(text for known, text in FIXED_ACTIONS if known == action)

    def build_mouse_buttons(self):
        """A lista dos botões do controle em uso; cada linha abre a escolha da função."""
        name = self.nav_reader.name if self.nav_reader is not None else None
        dialog = Dialog(self.win, _("Mouse mode buttons"), (720, 760),
                        ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Save"), Gtk.ResponseType.OK)),
                        track=self._track_navigation_window)
        dialog.identity = self.device_fingerprint           # o controle em uso pode mudar com a janela aberta
        dialog.actions = dict(settings_for(self.data, dialog.identity).actions)
        dialog.rows = {}
        title = Gtk.Label(label=_("Controller: {name}").format(name=name) if name else _("Any controller"), xalign=0)
        title.get_style_context().add_class("settings-title")
        title.set_ellipsize(Pango.EllipsizeMode.END)
        content = dialog.get_content_area()
        content.pack_start(title, False, False, 0)
        rows = [(code, friendly_button_label(code), "") for code in ASSIGNABLE]
        listing = self._remap_list(rows, lambda code: self.choose_mouse_action(dialog, code), dialog.rows)
        for button in dialog.rows.values():
            button.set_size_request(380, 42)
            button.get_child().set_ellipsize(Pango.EllipsizeMode.END)       # um comando pode ser longo
            button.get_child().set_max_width_chars(44)
        content.pack_start(listing, True, True, 0)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_M)
        dialog.reset = Button(_("Restore defaults"), lambda _button: self._set_mouse_actions(dialog, DEFAULT_ACTIONS))
        footer.pack_start(dialog.reset, False, False, 0)
        content.pack_start(footer, False, False, 0)
        self._set_mouse_actions(dialog, dialog.actions)
        self.watch_unsaved(dialog, lambda: dialog.actions)
        dialog.connect("key-press-event", self.on_keyboard_key)
        return dialog

    def _set_mouse_actions(self, dialog, actions):
        dialog.actions = dict(actions)
        for code, button in dialog.rows.items():
            button.get_child().set_text(self.mouse_action_text(dialog.actions.get(code)))

    def open_mouse_buttons(self, *_args):
        dialog = self.build_mouse_buttons()
        dialog.show_all()
        dialog.rows[ASSIGNABLE[0]].grab_focus()
        if dialog.run() == Gtk.ResponseType.OK:
            self.save_mouse_actions(dialog.identity, dialog.actions)
        dialog.destroy()

    def save_mouse_actions(self, identity, actions):
        data = self.collect_config()
        if identity:
            data["mouse_profiles"] = {**data["mouse_profiles"], identity: actions_to_json(actions)}
        else:
            data["mouse_actions"] = actions_to_json(actions)
        # Se não gravar, fica como mudança pendente e vai na próxima gravação, como no Remapear.
        self.data.update({key: data[key] for key in ("mouse_actions", "mouse_profiles")})
        if self._save(data):
            self.status.set_text(_("Mouse mode buttons saved."))

    # --- a função de um botão ---------------------------------------------------------------------
    def build_mouse_action(self, parent, code, action):
        dialog = Dialog(parent, _("Function of {button}").format(button=friendly_button_label(code)), (520, 330),
                        ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("OK"), Gtk.ResponseType.OK)),
                        track=self._track_navigation_window)
        content = dialog.get_content_area()
        dialog.choice = Dropdown(on_select=lambda _index: refresh())
        for _action, text in FIXED_ACTIONS:
            dialog.choice.append_text(text)
        dialog.choice.append_text(_("Key combination"))
        dialog.choice.append_text(_("Command or script"))
        content.pack_start(dialog.choice, False, False, 0)

        draft = {"keys": list(action.value) if action is not None and action.kind == "keys" else []}
        dialog.draft = draft
        dialog.keys_button = Button("", lambda _button: self._begin_keyboard_capture(MOUSE_KEYS), size=(-1, 48))
        dialog.command = TextField(action.value if action is not None and action.kind == "command" else "",
                                   _("Command or path of the script"),
                                   lambda field: self.open_virtual_keyboard(field, dialog))
        dialog.extras = {}
        for index, text, item in ((KEYS_INDEX, _("Keys"), dialog.keys_button),
                                  (COMMAND_INDEX, _("Command, run without a terminal"), dialog.command)):
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
            group.pack_start(Gtk.Label(label=text, xalign=0), False, False, 0)
            group.pack_start(item, False, False, 0)
            group.show_all()
            group.set_no_show_all(True)
            dialog.extras[index] = group
            content.pack_start(group, False, False, 0)

        def refresh():
            dialog.keys_button.set_label(self.app_keys_text(draft["keys"]) if draft["keys"] else _("Choose the keys"))
            for index, group in dialog.extras.items():
                group.set_visible(index == dialog.choice.get_active())
        draft["refresh"] = refresh
        fixed = [known for known, _text in FIXED_ACTIONS]
        dialog.choice.set_active(KEYS_INDEX if draft["keys"] else COMMAND_INDEX if dialog.command.get_text()
                                 else fixed.index(action))
        refresh()
        self.watch_unsaved(dialog, lambda: self.chosen_mouse_action(dialog)[0])
        dialog.connect("key-press-event", self.on_keyboard_key)
        return dialog

    def chosen_mouse_action(self, dialog):
        """(ação, motivo de não servir) do que está na janela."""
        index = dialog.choice.get_active()
        if index < len(FIXED_ACTIONS):
            return FIXED_ACTIONS[index][0], None
        if index == KEYS_INDEX:
            keys = tuple(dialog.draft["keys"])
            return Action("keys", keys), None if keys else _("Choose the keys this button presses.")
        command = dialog.command.get_text().strip()
        return Action("command", command), None if command else _("Type the command this button runs.")

    def choose_mouse_action(self, parent, code):
        dialog = self.build_mouse_action(parent, code, parent.actions.get(code))
        previous, self.active_app_dialog = self.active_app_dialog, dialog
        self.mouse_keys_draft = dialog.draft
        dialog.show_all()
        dialog.choice.grab_focus()
        while dialog.run() == Gtk.ResponseType.OK:
            action, problem = self.chosen_mouse_action(dialog)
            if problem is None:
                actions = {**parent.actions, code: action}
                self._set_mouse_actions(parent, {each: known for each, known in actions.items() if known is not None})
                break
            MessageDialog(dialog, problem, track=self._track_navigation_window).ask()
        self.mouse_keys_draft = None
        self.active_app_dialog = previous
        dialog.destroy()

    def apply_mouse_keys_capture(self, codes):
        """Guarda as teclas capturadas para o botão. Devolve o motivo da recusa ou None."""
        if not keyboard_mapping.combo_ordinary_keys(codes):
            return _("Modifier keys (Shift, Ctrl, Alt, Super...) cannot be used alone.")
        if len(codes) > keyboard_mapping.MAX_COMBO_KEYS:
            return _("Use at most {count} keys in the combination.").format(count=keyboard_mapping.MAX_COMBO_KEYS)
        # Modificadoras primeiro: é a ordem em que serão apertadas.
        self.mouse_keys_draft["keys"] = sorted(codes, key=lambda code: not keyboard_mapping.is_modifier_code(code))
        self.mouse_keys_draft["refresh"]()
        return None
