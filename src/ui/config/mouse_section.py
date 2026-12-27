"""Seção "Modo mouse": a combinação que o liga, as velocidades e a função de cada botão, também por programa."""
from __future__ import annotations

import os
import shlex
from pathlib import Path

from i18n import _
from input import app_shortcuts, keyboard as keyboard_mapping
from input.mouse import (
    ASSIGNABLE, BACK, BACKSPACE, BRIGHTER, CLOSE_WINDOW, COPY, CUT, DARKER, DEFAULT_ACTIONS, DELETE, ENTER, ESCAPE,
    FORWARD, HOME,
    LEFT_CLICK, MAXIMIZE, MAX_SPEED, MIDDLE_CLICK, MINIMIZE, MIN_SPEED, MUTE, NEXT_TRACK, NEXT_WINDOW, NOTHING, PASTE,
    PLAY_PAUSE, PREVIOUS_TRACK, PREVIOUS_WINDOW, RIGHT_CLICK, SELECT_ALL, SPACE, TAB, TOGGLE_COMBO, UNDO, VOLUME_DOWN,
    VOLUME_UP, Action, Rule, actions_to_json, normalize_combo, normalize_rule_combo, rules_to_json,
    settings_for,
)
from launcher.rules import global_shortcut_home_codes
from system import user_tools
from system.x11_focus import WindowReader
from ui.common.app_identity import PROGRAM_CONFIG, PROGRAM_MONITOR
from ui.common.button_labels import friendly_button_label
from ui.common.dialogs import UI_GAP_M, UI_GAP_S, UI_GAP_XS
from ui.components.button import Button
from ui.components.dialog import Dialog, MessageDialog
from ui.components.dropdown import Dropdown
from ui.components.section import Section
from ui.components.slider import Slider
from ui.components.table import Column, Table
from ui.components.text_field import TextField
from ui.config.app_shortcuts import MOUSE_COMBO, MOUSE_KEYS, MOUSE_RULE_COMBO
from ui.config.file_picker import FilePicker
from ui.gtk import Gtk, Pango

# Os três tipos de função, na ordem da lista; cada um tem a sua parte na janela.
ACTION_TYPE, KEYS_TYPE, SCRIPT_TYPE = range(3)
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
    (PLAY_PAUSE, _("Play or pause")),
    (NEXT_TRACK, _("Next track")),
    (PREVIOUS_TRACK, _("Previous track")),
    (MUTE, _("Mute or unmute")),
    (VOLUME_UP, _("Volume up")),
    (VOLUME_DOWN, _("Volume down")),
    (Action("system", BRIGHTER), _("Brightness up")),
    (Action("system", DARKER), _("Brightness down")),
)
# Numa regra por programa, o botão que ela não muda fica com a função normal; não fazer nada é uma escolha à parte.
RULE_ACTIONS = ((None, _("Normal function")), (NOTHING, _("None")), *FIXED_ACTIONS[1:])
# As teclas prontas, escolhidas sem precisar de um teclado; depois delas vem "Outra combinação", que as captura.
KEY_ACTIONS = (
    (ENTER, _("Enter")),
    (BACKSPACE, _("Erase (Backspace)")),
    (DELETE, _("Delete key")),
    (ESCAPE, _("Esc")),
    (TAB, _("Tab")),
    (SPACE, _("Space bar")),
    (COPY, _("Copy (Ctrl+C)")),
    (PASTE, _("Paste (Ctrl+V)")),
    (CUT, _("Cut (Ctrl+X)")),
    (SELECT_ALL, _("Select all (Ctrl+A)")),
    (UNDO, _("Undo (Ctrl+Z)")),
)
OTHER_KEYS = len(KEY_ACTIONS)
NEW_RULE = -1


def open_programs() -> list:
    """(programa, título) das janelas abertas, um de cada programa, sem as do FastPad."""
    try:
        reader = WindowReader()
    except (RuntimeError, AttributeError):
        return []
    try:
        windows = reader.open_windows()
    except RuntimeError:
        return []
    finally:
        reader.close()
    found = {}
    for program, title in windows:
        if program.casefold() not in (PROGRAM_CONFIG, PROGRAM_MONITOR):
            found.setdefault(program.casefold(), (program, title))
    return sorted(found.values(), key=lambda each: each[0].casefold())


class MouseSectionMixin:
    mouse_rule_combo = ()           # a última combinação capturada para uma regra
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
            "mouse_rules": self.data["mouse_rules"],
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
        clash = self._mouse_combo_clash(combo)
        if clash:
            return clash
        self.mouse_combo = [] if set(combo) == set(TOGGLE_COMBO) else combo
        self.mouse_combo_button.set_label(self.mouse_combo_text())
        return None

    def _mouse_combo_clash(self, combo):
        """O atalho do FastPad com que estes botões se confundem, em texto, ou None."""
        for other, global_homes in self._global_button_sets():
            if app_shortcuts.buttons_clash(combo, other, global_homes):
                return _("These buttons clash with the global shortcut, which opens the Launcher.")
        for name, _keys, buttons in self.app_shortcut_rows():
            if app_shortcuts.buttons_clash(combo, buttons, global_shortcut_home_codes(self.button_mapping)):
                return _("These buttons clash with the shortcut of “{name}” ({buttons}).").format(
                    name=name, buttons=self.app_buttons_text(buttons))
        return None

    # --- as funções dos botões --------------------------------------------------------------------
    def mouse_action_text(self, action, fixed=FIXED_ACTIONS):
        for known, text in (*fixed, *KEY_ACTIONS):
            if known == action:
                return text
        if action.kind == "keys":
            return self.app_keys_text(action.value)
        return action.value

    def build_mouse_buttons(self):
        """Os botões do controle em uso, cada linha abre a escolha da função, e a tabela dos programas com as suas."""
        name = self.nav_reader.name if self.nav_reader is not None else None
        dialog = Dialog(self.win, _("Mouse mode buttons"), (720, 840),
                        ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Save"), Gtk.ResponseType.OK)),
                        track=self._track_navigation_window)
        dialog.identity = self.device_fingerprint           # o controle em uso pode mudar com a janela aberta
        settings = settings_for(self.data, dialog.identity)
        dialog.actions, dialog.rules = dict(settings.actions), list(settings.rules)
        dialog.fixed = FIXED_ACTIONS
        title = Gtk.Label(label=_("Controller: {name}").format(name=name) if name else _("Any controller"), xalign=0)
        title.get_style_context().add_class("settings-title")
        title.set_ellipsize(Pango.EllipsizeMode.END)
        content = dialog.get_content_area()
        content.pack_start(title, False, False, 0)
        content.pack_start(self._mouse_button_list(dialog), True, True, 0)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_M)
        dialog.reset = Button(_("Restore defaults"), lambda _button: self._set_mouse_actions(dialog, DEFAULT_ACTIONS))
        footer.pack_start(dialog.reset, False, False, 0)
        content.pack_start(footer, False, False, 0)
        self._add_mouse_rules(dialog, content)
        self._set_mouse_actions(dialog, dialog.actions)
        self.watch_unsaved(dialog, lambda: (dialog.actions, dialog.rules))
        dialog.connect("key-press-event", self.on_keyboard_key)
        return dialog

    def _mouse_button_list(self, dialog):
        """Os botões do controle e a função de cada um em `dialog.actions`; a linha abre a escolha."""
        dialog.rows = {}
        dialog.holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        return dialog.holder

    @staticmethod
    def mouse_buttons_text(code):
        """O nome de um botão ou de uma combinação deles."""
        return " + ".join(friendly_button_label(each) for each in (code if isinstance(code, tuple) else (code,)))

    @staticmethod
    def _widen_mouse_row(button):
        button.set_size_request(380, 42)
        button.get_child().set_ellipsize(Pango.EllipsizeMode.END)       # um comando pode ser longo
        button.get_child().set_max_width_chars(44)

    def _set_mouse_actions(self, dialog, actions):
        dialog.actions = dict(actions)
        codes = [*(code for code in actions if isinstance(code, tuple)), *ASSIGNABLE]
        if list(dialog.rows) != codes:                      # a primeira vez, ou mudaram as combinações
            for old in dialog.holder.get_children():
                old.destroy()
            dialog.rows = {}
            rows = [(code, self.mouse_buttons_text(code), "") for code in codes]
            listing = self._remap_list(rows, lambda code: self.choose_mouse_action(dialog, code), dialog.rows)
            for button in dialog.rows.values():
                self._widen_mouse_row(button)
            dialog.holder.pack_start(listing, True, True, 0)
            dialog.holder.show_all()
        for code, button in dialog.rows.items():
            button.get_child().set_text(self.mouse_action_text(dialog.actions.get(code), dialog.fixed))

    def open_mouse_buttons(self, *_args):
        dialog = self.build_mouse_buttons()
        dialog.show_all()
        dialog.rows[ASSIGNABLE[0]].grab_focus()
        if dialog.run() == Gtk.ResponseType.OK:
            self.save_mouse_actions(dialog.identity, dialog.actions, dialog.rules)
        dialog.destroy()

    def save_mouse_actions(self, identity, actions, rules=None):
        data = self.collect_config()
        if rules is not None:
            data["mouse_rules"] = rules_to_json(rules)
        if identity:
            data["mouse_profiles"] = {**data["mouse_profiles"], identity: actions_to_json(actions)}
        else:
            data["mouse_actions"] = actions_to_json(actions)
        # Se não gravar, fica como mudança pendente e vai na próxima gravação, como no Remapear.
        self.data.update({key: data[key] for key in ("mouse_actions", "mouse_profiles", "mouse_rules")})
        if self._save(data):
            self.status.set_text(_("Mouse mode buttons saved."))

    # --- a função de um botão ---------------------------------------------------------------------
    def build_mouse_action(self, parent, code, action):
        """O tipo da função (ação, teclas ou script) e, abaixo, só a parte dele."""
        dialog = Dialog(parent, _("Function of {button}").format(button=self.mouse_buttons_text(code)), (560, 380),
                        ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("OK"), Gtk.ResponseType.OK)),
                        track=self._track_navigation_window)
        dialog.fixed = parent.fixed
        fixed = [known for known, _text in dialog.fixed]
        named_keys = [known for known, _text in KEY_ACTIONS]
        kind = ACTION_TYPE if action in fixed else KEYS_TYPE if action.kind == "keys" else SCRIPT_TYPE
        draft = dialog.draft = {"keys": list(action.value) if kind == KEYS_TYPE and action not in named_keys else []}

        dialog.type = self._mouse_dropdown((_("Mouse, window or media"), _("Keys"), _("Script or command")),
                                           lambda: refresh())
        dialog.choice = self._mouse_dropdown([text for _action, text in dialog.fixed])
        dialog.keys = self._mouse_dropdown([*(text for _action, text in KEY_ACTIONS), _("Another combination")],
                                           lambda: refresh(), _("Choose the keys"))
        dialog.keys_button = Button("", lambda _button: self._begin_keyboard_capture(MOUSE_KEYS), size=(-1, 48))
        dialog.file_button = Button(_("Choose file..."), lambda _button: self.choose_mouse_script(dialog), size=(-1, 48))
        dialog.command = TextField(action.value if kind == SCRIPT_TYPE else "", _("No file chosen"),
                                   lambda field: self.open_virtual_keyboard(field, dialog))
        content = dialog.get_content_area()
        content.pack_start(self._labeled(_("Type of function"), dialog.type), False, False, 0)
        dialog.parts = (self._labeled(_("Function"), dialog.choice),
                        self._labeled(_("Keys"), dialog.keys, dialog.keys_button),
                        self._labeled(_("File or command, run without a terminal"), dialog.file_button, dialog.command))
        for part in dialog.parts:
            part.show_all()
            part.set_no_show_all(True)
            content.pack_start(part, False, False, 0)

        def refresh():
            dialog.keys_button.set_label(self.app_keys_text(draft["keys"]) if draft["keys"] else _("Press the keys"))
            dialog.keys_button.set_visible(dialog.keys.get_active() == OTHER_KEYS)
            for index, part in enumerate(dialog.parts):
                part.set_visible(index == dialog.type.get_active())
        draft["refresh"] = refresh
        dialog.type.set_active(kind)
        dialog.choice.set_active(fixed.index(action) if kind == ACTION_TYPE else 0)
        if kind == KEYS_TYPE:
            dialog.keys.set_active(named_keys.index(action) if action in named_keys else OTHER_KEYS)
        refresh()
        self.watch_unsaved(dialog, lambda: self.chosen_mouse_action(dialog))
        dialog.connect("key-press-event", self.on_keyboard_key)
        return dialog

    @staticmethod
    def _mouse_dropdown(texts, on_select=lambda: None, placeholder=""):
        dropdown = Dropdown(placeholder=placeholder, on_select=lambda _index: on_select())
        for text in texts:
            dropdown.append_text(text)
        return dropdown

    @staticmethod
    def _labeled(text, *items):
        group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
        for item in (Gtk.Label(label=text, xalign=0), *items):
            group.pack_start(item, False, False, 0)
        return group

    def chosen_mouse_action(self, dialog):
        """(ação, motivo de não servir) do que está na janela."""
        kind = dialog.type.get_active()
        if kind == ACTION_TYPE:
            return dialog.fixed[dialog.choice.get_active()][0], None
        if kind == KEYS_TYPE:
            index = dialog.keys.get_active()
            if 0 <= index < OTHER_KEYS:
                return KEY_ACTIONS[index][0], None
            keys = tuple(dialog.draft["keys"]) if index == OTHER_KEYS else ()
            return Action("keys", keys), None if keys else _("Choose the keys this button presses.")
        command = dialog.command.get_text().strip()
        return Action("command", command), None if command else _("Choose the file or type the command this button runs.")

    def choose_mouse_script(self, dialog):
        """Escolhe o arquivo pelas pastas, a partir da do atual."""
        try:
            current = Path(shlex.split(dialog.command.get_text())[0]).expanduser()
        except (ValueError, IndexError, RuntimeError):
            current = Path()
        folder = current.parent if current.is_absolute() and current.parent.is_dir() else Path.home()
        picker = FilePicker(dialog, _("Choose script"), folder, track=self._track_navigation_window)
        picker.connect("key-press-event", self.on_keyboard_key)
        picker.show_all()
        accepted = picker.run() == Gtk.ResponseType.ACCEPT
        picker.destroy()
        if accepted and self._may_run(dialog, picker.selected):
            dialog.command.set_text(shlex.quote(str(picker.selected)))      # o caminho pode ter espaços
        dialog.file_button.grab_focus()

    def _may_run(self, dialog, path):
        """O arquivo pode ser executado; se não, oferece permitir. False: não usar o arquivo."""
        if os.access(path, os.X_OK):
            return True
        answer = MessageDialog(
            dialog, _("Allow “{name}” to run?").format(name=path.name),
            _("This file is not marked as executable, and the button could not run it."),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Allow"), Gtk.ResponseType.OK)),
            track=self._track_navigation_window, kind=Gtk.MessageType.QUESTION).ask()
        if answer != Gtk.ResponseType.OK:
            return False
        try:
            user_tools.allow_running(path)
        except OSError as exc:
            MessageDialog(dialog, _("Could not allow the file to run: {error}").format(error=exc.strerror),
                          track=self._track_navigation_window).ask()
            return False
        return True

    def choose_mouse_action(self, parent, code):
        dialog = self.build_mouse_action(parent, code, parent.actions.get(code))
        previous, self.active_app_dialog = self.active_app_dialog, dialog
        self.mouse_keys_draft = dialog.draft
        dialog.show_all()
        dialog.type.grab_focus()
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
        (parent.rows.get(code) or parent.add_combo).grab_focus()

    # --- as funções por programa ------------------------------------------------------------------
    def _add_mouse_rules(self, dialog, content):
        """A tabela dos programas com funções próprias; confirmar numa linha abre a regra."""
        dialog.model = Gtk.ListStore(str, str, str)
        dialog.table = Table(dialog.model, (Column(_("Program"), 0, 130), Column(_("Window title"), 1, 150),
                                            Column(_("Functions"), 2)),
                             lambda index: self.edit_mouse_rule(dialog, index), min_height=130)
        content.pack_start(self._labeled(_("Programs with their own functions, with any controller"), dialog.table.scroller),
                           False, False, 0)
        dialog.add = Button(_("Add program"), lambda _button: self.edit_mouse_rule(dialog, NEW_RULE))
        dialog.add.set_halign(Gtk.Align.START)
        content.pack_start(dialog.add, False, False, 0)
        self._set_mouse_rules(dialog, dialog.rules)

    def _set_mouse_rules(self, dialog, rules):
        dialog.rules = list(rules)
        dialog.model.clear()
        for rule in dialog.rules:
            dialog.model.append((rule.program, rule.title or _("Any"), self._mouse_rule_summary(rule)))

    def _mouse_rule_summary(self, rule):
        return ", ".join(f"{self.mouse_buttons_text(code)}: {self.mouse_action_text(action, RULE_ACTIONS)}"
                         for code, action in rule.actions.items()) or _("Normal function")

    def build_mouse_rule(self, parent, rule=None):
        """Uma regra: o programa, escolhido entre os abertos, o trecho do título e os botões que mudam."""
        remove = ((_("Remove"), Gtk.ResponseType.REJECT),) if rule is not None else ()
        dialog = Dialog(parent, _("Program with its own functions"), (720, 820),
                        ((_("Cancel"), Gtk.ResponseType.CANCEL), *remove, (_("OK"), Gtk.ResponseType.OK)),
                        track=self._track_navigation_window)
        dialog.fixed = RULE_ACTIONS
        content = dialog.get_content_area()
        programs = open_programs()
        dialog.programs = [program for program, _title in programs]
        if rule is not None and rule.program.casefold() not in [each.casefold() for each in dialog.programs]:
            programs.insert(0, (rule.program, ""))
            dialog.programs.insert(0, rule.program)
        dialog.program = Dropdown(placeholder=_("Choose the program"), empty_text=_("No program open"))
        for program, title in programs:
            dialog.program.append_text(f"{program} – {title}" if title else program)
        if rule is not None:
            dialog.program.set_active([each.casefold() for each in dialog.programs].index(rule.program.casefold()))
        elif not programs:
            dialog.program.set_active(0)
        dialog.title_field = TextField(rule.title if rule is not None else "", _("Any window of the program"),
                                       lambda field: self.open_virtual_keyboard(field, dialog))
        for text, item in ((_("Program (open windows)"), dialog.program),
                           (_("Only when the window title contains (for example, the name of a site)"), dialog.title_field)):
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
            group.pack_start(Gtk.Label(label=text, xalign=0), False, False, 0)
            group.pack_start(item, False, False, 0)
            content.pack_start(group, False, False, 0)
        content.pack_start(self._mouse_button_list(dialog), True, True, 0)
        dialog.add_combo = Button(_("Add button combination"), lambda _button: self.add_mouse_rule_combo(dialog),
                                  tooltip=_("Hold the first button and press the other on the controller"))
        dialog.add_combo.set_halign(Gtk.Align.START)
        content.pack_start(dialog.add_combo, False, False, 0)
        self._set_mouse_actions(dialog, rule.actions if rule is not None else {})
        self.watch_unsaved(dialog, lambda: (dialog.program.get_active(), dialog.title_field.get_text(), dialog.actions))
        dialog.connect("key-press-event", self.on_keyboard_key)
        return dialog

    def chosen_mouse_rule(self, dialog, others):
        """(regra, motivo de não servir) do que está na janela; `others` são as outras regras."""
        index = dialog.program.get_active()
        if index < 0:
            return None, _("Choose the program. It needs to be open to appear in the list.")
        rule = Rule(dialog.programs[index], dialog.title_field.get_text().strip(), dialog.actions)
        if not rule.actions:
            return None, _("Choose the function of at least one button.")
        same = (rule.program.casefold(), rule.title.casefold())
        if any((other.program.casefold(), other.title.casefold()) == same for other in others):
            return None, _("There is already an entry for this program with the same title.")
        return rule, None

    def edit_mouse_rule(self, parent, index):
        old = None if index == NEW_RULE else parent.rules[index]
        others = [rule for rule in parent.rules if rule is not old]
        dialog = self.build_mouse_rule(parent, old)
        dialog.show_all()
        dialog.program.grab_focus()
        while (response := dialog.run()) in (Gtk.ResponseType.OK, Gtk.ResponseType.REJECT):
            if response == Gtk.ResponseType.REJECT:
                self._set_mouse_rules(parent, others)
                break
            rule, problem = self.chosen_mouse_rule(dialog, others)
            if problem is None:
                self._set_mouse_rules(parent, [rule if each is old else each for each in parent.rules]
                                      if old is not None else [*others, rule])
                break
            MessageDialog(dialog, problem, track=self._track_navigation_window).ask()
        dialog.destroy()
        self._focus(parent.table if parent.rules else parent.add, select_tree=True, row_index=index if old else len(parent.rules))

    def add_mouse_rule_combo(self, dialog):
        """Captura a combinação no controle e abre a escolha da função dela."""
        previous, self.active_app_dialog = self.active_app_dialog, dialog
        self.mouse_rule_combo = ()
        self._begin_button_capture(MOUSE_RULE_COMBO)
        self.active_app_dialog = previous
        if self.mouse_rule_combo:
            self.choose_mouse_action(dialog, self.mouse_rule_combo)

    def apply_mouse_rule_combo_capture(self, codes):
        """Usa os botões capturados, na ordem. Devolve o motivo da recusa ou None."""
        combo = normalize_rule_combo(codes)
        if not combo:
            return _("Use two to four buttons, without HOME. Release everything and try again.")
        clash = self._mouse_combo_clash(list(combo))
        if clash is None:
            self.mouse_rule_combo = combo
        return clash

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
