"""Captura do novo botão, tecla ou combinação na tela Remapear."""
from __future__ import annotations

import time

from config.schema import DEFAULT_BUTTON_MAPPING
from devices import key_reader as key_capture
from devices.identity import ecodes
from i18n import _
from input import keyboard as keyboard_mapping
from input.gamepad import normalize_pad_combo
from input.mouse import HAT_BUTTONS
from system.desktop import shortcuts as key_shortcuts
from ui.common import timers
from ui.common.button_labels import friendly_button_label, pad_shortcut_text
from ui.components.dialog import Dialog
from ui.config.app_shortcuts import APP_ACTION, MOUSE_COMBO, MOUSE_KEYS, MOUSE_RULE_COMBO
from ui.gtk import Gdk, GLib, Gtk

COMBO_CAPTURES = ("home", APP_ACTION, MOUSE_COMBO, MOUSE_RULE_COMBO)       # captam um conjunto de botões, não um só
COMBO_ACTIONS = (keyboard_mapping.GLOBAL_ACTION, APP_ACTION, MOUSE_KEYS)        # idem, para teclas

class CaptureMixin:
    SINGLE_KEY_WAIT_MS = 450     # uma tecla sozinha espera um instante por uma segunda tecla (F1+F2)

    def _begin_button_capture(self, function_key):
        """Open a dedicated waiting dialog while the reader captures the next key."""
        if self.capture_dialog is not None:
            return
        self.pending_button_capture = function_key
        from_remap = function_key not in (APP_ACTION, MOUSE_COMBO, MOUSE_RULE_COMBO)
        if from_remap:
            self.remap_status.set_text(_("Waiting for input..."))
        outer_dialog = self.active_remap_dialog if from_remap else self.active_app_dialog
        capture = Dialog(outer_dialog or self.win, _("Capture button"), (360, 150), ((_("Cancel"), Gtk.ResponseType.CANCEL),),
                         track=self._track_navigation_window)
        label = Gtk.Label(label=_("Waiting for input..."))
        label.set_justify(Gtk.Justification.CENTER)
        capture.get_content_area().pack_start(label, True, True, 0)
        progress = Gtk.Label(label="")                  # só enche quando o usuário começa a segurar botões
        progress.get_style_context().add_class("help-text")
        progress.set_line_wrap(True)
        capture.get_content_area().pack_start(progress, False, False, 0)
        self.capture_progress = progress
        self.pad_capture = {"held": set(), "peak": [], "hats": {}}
        capture.connect("key-press-event", self.on_keyboard_key)
        self.capture_dialog = capture
        self.active_app_dialog = capture
        self.set_remap_highlight(function_key)
        capture.show_all()
        response = capture.run()
        if response != Gtk.ResponseType.OK and self.pending_button_capture == function_key:
            self.pending_button_capture = None
            if from_remap:
                self.remap_status.set_text(_("Capture canceled."))
        capture.destroy()
        self.capture_progress = None
        self.pad_capture = None
        self.set_remap_highlight(None)
        self.capture_dialog = None
        self.capture_ended = time.monotonic()
        self.active_app_dialog = outer_dialog

    def capture_from_other_controller(self):
        """O botão de um controle não serve para o perfil de outro: diz qual é o esperado."""
        if self.capture_progress is not None:
            self.capture_progress.set_text(_("Use the controller being remapped."))

    def _pad_capture_event(self, code, value):
        """Captura da combinação do atalho global (thread principal): vale o conjunto segurado ao soltar."""
        capture = self.pad_capture
        function_key = self.pending_button_capture
        if function_key not in COMBO_CAPTURES or capture is None:
            return GLib.SOURCE_REMOVE
        progress = getattr(self, "capture_progress", None)
        if value == 1:
            capture["held"].add(code)
            if code not in capture["peak"]:
                capture["peak"].append(code)
            if progress is not None:
                shown = " + ".join(friendly_button_label(c) for c in capture["peak"])
                progress.set_text(_("{buttons} + …  (release to confirm)").format(buttons=shown))
            return GLib.SOURCE_REMOVE
        capture["held"].discard(code)
        peak = list(capture["peak"])
        if not peak:
            return GLib.SOURCE_REMOVE          # soltar algo que já estava segurado antes da captura
        if len(peak) > 4:
            capture["peak"] = []
            if progress is not None:
                progress.set_text(_("Use at most 4 buttons. Release everything and try again."))
            return GLib.SOURCE_REMOVE
        apply = {APP_ACTION: self.apply_app_buttons_capture, MOUSE_COMBO: self.apply_mouse_combo_capture,
                 MOUSE_RULE_COMBO: self.apply_mouse_rule_combo_capture}.get(function_key)
        if apply is not None:
            error = apply(peak)
            if error:
                capture["peak"] = []
                if progress is not None:
                    progress.set_text(error)
                return GLib.SOURCE_REMOVE
            self.pending_button_capture = None
            if self.capture_dialog is not None:
                self.capture_dialog.response(Gtk.ResponseType.OK)
            return GLib.SOURCE_REMOVE
        if len(peak) == 1:
            return self._finish_button_capture("home", peak[0])          # um botão: só o HOME do atalho padrão
        return self._finish_pad_combo_capture(peak)

    def _hat_combo_event(self, axis, direction):
        """D-pad por eixo numa combinação do modo mouse, que o lê como botões: 0 solta a direção anterior."""
        capture = self.pad_capture
        if capture is None:
            return GLib.SOURCE_REMOVE
        before = capture["hats"].pop(axis, None)
        if before is not None:
            self._pad_capture_event(before, 0)
        if direction:
            capture["hats"][axis] = HAT_BUTTONS[axis][direction > 0]
            self._pad_capture_event(capture["hats"][axis], 1)
        return GLib.SOURCE_REMOVE

    def _hat_capture_event(self, function_key, direction):
        """D-pad por eixo (hat) durante a captura: vale como o botão do direcional daquela direção."""
        if self.pending_button_capture != function_key:
            return GLib.SOURCE_REMOVE
        if function_key.startswith("dpad_"):
            return self._finish_button_capture(function_key, DEFAULT_BUTTON_MAPPING[f"dpad_{direction}"])
        progress = getattr(self, "capture_progress", None)
        if progress is not None:
            progress.set_text(_("The D-pad can only be used for the D-pad functions. Press a button."))
        return GLib.SOURCE_REMOVE

    def _finish_pad_combo_capture(self, combo):
        if self.pending_button_capture != "home":
            return GLib.SOURCE_REMOVE
        self.pending_button_capture = None
        self.pad_combo_draft = normalize_pad_combo(combo)
        self._refresh_pad_shortcut_button()
        self.remap_status.set_text(self.REMAP_HINT)
        self.update_button_action_labels()
        if self.capture_dialog is not None:
            self.capture_dialog.response(Gtk.ResponseType.OK)
        return GLib.SOURCE_REMOVE

    def _finish_button_capture(self, function_key, code):
        if self.pending_button_capture != function_key:
            return GLib.SOURCE_REMOVE
        self.pending_button_capture = None
        if function_key == "home":
            self.pad_combo_draft = []          # um botão só volta ao atalho padrão (HOME + SELECT + START)
        self.remap_draft[function_key] = int(code)
        button = self.remap_capture_buttons.get(function_key)
        if button is not None:
            button.set_label(friendly_button_label(int(code)))
        self._refresh_pad_shortcut_button()
        self.remap_status.set_text(self.REMAP_HINT)      # o botão já mostra o novo valor (0.11.0)
        self.update_button_action_labels()
        if self.capture_dialog is not None:
            self.capture_dialog.response(Gtk.ResponseType.OK)
        return GLib.SOURCE_REMOVE

    # --- remapeamento do TECLADO ----------------------------------------------------------
    def apply_keyboard_capture(self, action, key_name):
        """Atribui `key_name` à ação no rascunho. Retorna a mensagem de erro ou None."""
        error = keyboard_mapping.validate_assignment(
            self.keyboard_draft, action, key_name,
            global_name=None if keyboard_mapping.is_real_combo(self.hotkey_draft.get("combo"))
            else self.hotkey_draft.get("name"))
        if error:
            return error
        self.keyboard_draft = keyboard_mapping.assign(self.keyboard_draft, action, key_name)
        button = self.keyboard_capture_buttons.get(action)
        if button is not None:
            button.set_label(keyboard_mapping.key_label(self.keyboard_draft[action]))
        drawing = getattr(self, "keyboard_drawing", None)
        if drawing is not None:
            drawing.queue_draw()
        return None

    def apply_global_hotkey_capture(self, key_name, code, modifiers=None, extra_keys=None):
        """Define o atalho global no rascunho: uma tecla (nome GDK + código evdev) ou uma combinação.

        `modifiers` = {"ctrl": bool, "alt": bool, "shift": bool, "meta": bool} segurados junto com a tecla;
        `extra_keys` = outras teclas comuns seguradas (0.12.0: F1+F2). Com alguma modificadora ou tecla extra o
        atalho é uma combinação (ex.: Ctrl+Alt+F8). Combinações que o sistema já usa são recusadas.
        Retorna a mensagem de erro ou None.
        """
        code = keyboard_mapping.valid_code(code)
        if code is None:
            return _("Could not identify the code of this key.")
        if keyboard_mapping.is_modifier_code(code):
            return _("Modifier keys (Shift, Ctrl, Alt, Super...) cannot be used alone.")
        key_name = key_name or ""      # vazio = tecla que o X11 não nomeia (ex.: NitroSense), identificada só pelo código
        modifiers = modifiers or {}
        extra = [c for c in (keyboard_mapping.valid_code(item) for item in (extra_keys or ()))
                 if c is not None and c != code and not keyboard_mapping.is_modifier_code(c)]
        if extra or any(modifiers.get(name) for name in ("ctrl", "alt", "shift", "meta")):
            combo = keyboard_mapping.combo_from_capture(
                code, ctrl=modifiers.get("ctrl"), alt=modifiers.get("alt"),
                shift=modifiers.get("shift"), meta=modifiers.get("meta"), extra_keys=extra)
            error = keyboard_mapping.validate_combo(combo)
            if error:
                return error
            error = (key_shortcuts.find_conflict(combo, self.shortcut_key_name, self.desktop.shortcuts())
                     or self.global_keys_conflict(combo))
            if error:
                return error
            self.hotkey_draft = {"code": int(code), "name": keyboard_mapping.canonical(key_name), "combo": combo}
        else:
            if key_name:
                error = keyboard_mapping.validate_global_hotkey(self.keyboard_draft, key_name)
                if error:
                    return error
            error = self.global_keys_conflict([code])
            if error:
                return error
            self.hotkey_draft = {"code": int(code), "name": keyboard_mapping.canonical(key_name), "combo": []}
        self._refresh_global_hotkey_button()
        return None

    def shortcut_key_name(self, code):
        """Nome da tecla (minúsculo, estilo X11) para comparar com os atalhos do sistema."""
        name = self.gdk_name_for_evdev_code(code).lower()
        return name or key_shortcuts.key_name_from_evdev(code, ecodes)

    def _refresh_global_hotkey_button(self):
        button = self.keyboard_capture_buttons.get(keyboard_mapping.GLOBAL_ACTION)
        if button is not None:
            button.set_label(self.hotkey_text(self.hotkey_draft))
        drawing = getattr(self, "keyboard_drawing", None)
        if drawing is not None:
            drawing.queue_draw()

    def _begin_global_hotkey_capture(self):
        self._begin_keyboard_capture(keyboard_mapping.GLOBAL_ACTION)

    def _on_keyboard_row_clicked(self, action):
        if action == keyboard_mapping.GLOBAL_ACTION:
            self._begin_global_hotkey_capture()
        else:
            self._begin_keyboard_capture(action)

    def _on_keyboard_capture_key(self, _dialog, event, action, message_label):
        """Qualquer tecla (inclusive Esc) é capturada; modificadoras/duplicadas mostram o motivo."""
        name = keyboard_mapping.canonical(Gdk.keyval_name(Gdk.keyval_to_lower(event.keyval)) or "")
        if action in COMBO_ACTIONS:
            code = keyboard_mapping.evdev_code_from_hardware_keycode(event.hardware_keycode)
            self._global_key_down(code, name, message_label)
            return True
        error = self.apply_keyboard_capture(action, name)
        if error:
            message_label.set_text(error)
        else:
            self.keyboard_capture_dialog.response(Gtk.ResponseType.OK)
        return True

    def _on_keyboard_capture_key_release(self, _dialog, event, action, _message_label):
        if action in COMBO_ACTIONS:
            self._global_key_up(keyboard_mapping.evdev_code_from_hardware_keycode(event.hardware_keycode))
        return True

    # --- captura do atalho global por teclado (0.12.0): segurar/soltar decide a combinação ----------
    def _global_capture_state(self):
        if getattr(self, "combo_capture", None) is None:
            self.combo_capture = keyboard_mapping.ComboCapture()
        return self.combo_capture

    def _cancel_single_key_timer(self):
        self.single_key_timer = timers.cancel(getattr(self, "single_key_timer", None))

    def _global_key_down(self, code, name, message_label=None):
        """Tecla pressionada (vinda do GTK ou do evdev; o mesmo evento repetido não muda nada)."""
        message = message_label or getattr(self, "keyboard_capture_message", None)
        state = self._global_capture_state().press(code)
        if state is None or message is None:
            return
        self._cancel_single_key_timer()
        if state.kind == "modifiers":
            groups = [g for g, codes in keyboard_mapping.MODIFIER_GROUPS if any(c in codes for c in state.combo)]
            message.set_text(_("{keys} + …  (now press the other key)").format(keys=" + ".join(groups)))
        elif state.kind == "combo":
            self._commit_global_capture(state, code, name, message)
        elif state.kind == "single":
            label = keyboard_mapping.hotkey_label(code, name, ecodes)
            message.set_text(_("{key} + …  (hold another key with it, or release to use only {key})").format(key=label))
            self.single_key_timer = GLib.timeout_add(
                self.SINGLE_KEY_WAIT_MS, self._single_key_timeout, code, name, message)

    def _single_key_timeout(self, code, name, message):
        self.single_key_timer = None
        capture = self._global_capture_state()
        if capture.held and code in capture.held:
            self._commit_global_capture(capture._state(), code, name, message)
        return GLib.SOURCE_REMOVE

    def _global_key_up(self, code):
        capture = self._global_capture_state()
        state = capture.release(code)
        if state is None or state.kind != "single":
            return
        self._cancel_single_key_timer()
        message = getattr(self, "keyboard_capture_message", None)
        if message is not None:
            self._commit_global_capture(state, state.combo[-1], self.gdk_name_for_evdev_code(state.combo[-1]), message)

    def _commit_global_capture(self, state, code, name, message):
        """Tenta usar o que foi segurado como atalho; erro mostra o motivo e continua esperando."""
        combo = state.combo
        flags = {group: any(c in codes for c in combo) for group, codes in keyboard_mapping.MODIFIER_GROUPS}
        modifiers = {"ctrl": flags["CTRL"], "alt": flags["ALT"], "shift": flags["SHIFT"], "meta": flags["SUPER"]}
        extra = [c for c in keyboard_mapping.combo_ordinary_keys(combo) if c != code]
        if self.mouse_keys_draft is not None:
            error = self.apply_mouse_keys_capture(combo)
        elif self.app_shortcut_draft is not None:
            error = self.apply_app_keys_capture(combo)
        else:
            error = self.apply_global_hotkey_capture(
                name or self.gdk_name_for_evdev_code(code), code, modifiers, extra)
        self._global_capture_state().mark_consumed()
        dialog = getattr(self, "keyboard_capture_dialog", None)
        if error:
            message.set_text(error)
        elif dialog is not None:
            dialog.response(Gtk.ResponseType.OK)

    @staticmethod
    def gdk_name_for_evdev_code(code):
        """Nome GDK da tecla (ex.: "F12"), ou "" se o X11 não a nomeia (NitroSense e teclas acima de 247)."""
        if code in keyboard_mapping.NITRO_ALIAS_CODES or code + 8 > 255:
            return ""
        try:
            found, _keys, keyvals = Gdk.Keymap.get_default().get_entries_for_keycode(code + 8)
        except Exception:
            return ""
        if not found or not keyvals or not keyvals[0]:
            return ""
        return keyboard_mapping.canonical(Gdk.keyval_name(keyvals[0]) or "")

    def _on_evdev_global_key(self, code, held):
        """Tecla vista pelo evdev durante a captura do atalho global (qualquer código, inclusive Nitro)."""
        if getattr(self, "keyboard_capture_dialog", None) is None or getattr(self, "keyboard_capture_message", None) is None:
            return GLib.SOURCE_REMOVE
        self._global_key_down(code, self.gdk_name_for_evdev_code(code))
        return GLib.SOURCE_REMOVE

    def _on_evdev_global_release(self, code):
        if getattr(self, "keyboard_capture_dialog", None) is not None:
            self._global_key_up(code)
        return GLib.SOURCE_REMOVE

    def _begin_keyboard_capture(self, action):
        if getattr(self, "keyboard_capture_dialog", None) is not None:
            return
        is_global = action in COMBO_ACTIONS
        parent = self.active_app_dialog if action in (APP_ACTION, MOUSE_KEYS) else getattr(self, "remap_dialog_widget", None)
        capture = Dialog(parent, _("Capture key"), (420, 170), ((_("Cancel"), Gtk.ResponseType.CANCEL),),
                         track=self._track_navigation_window)
        prompt = Gtk.Label(label=_("Waiting for input..."))
        prompt.set_justify(Gtk.Justification.CENTER)
        message = Gtk.Label(label="")
        message.get_style_context().add_class("help-text")
        message.set_line_wrap(True)
        capture.get_content_area().pack_start(prompt, True, True, 0)
        capture.get_content_area().pack_start(message, False, False, 0)
        capture.connect("key-press-event", self._on_keyboard_capture_key, action, message)
        capture.connect("key-release-event", self._on_keyboard_capture_key_release, action, message)
        self.combo_capture = keyboard_mapping.ComboCapture() if is_global else None
        self.single_key_timer = None
        self.keyboard_capture_dialog = capture
        previous_dialog = self.active_app_dialog
        self.active_app_dialog = capture
        self.set_keyboard_highlight(action)
        capture.show_all()
        reader = None
        if is_global:
            # O X11 não enxerga teclas acima do código 247 (ex.: NitroSense = 425): lemos também do evdev.
            self.keyboard_capture_message = message
            reader = key_capture.KeyCapture(
                lambda code, held: GLib.idle_add(self._on_evdev_global_key, code, held))
            reader.on_release = lambda code: GLib.idle_add(self._on_evdev_global_release, code)
            reader.start()
        capture.run()
        if reader is not None:
            reader.stop()
        self._cancel_single_key_timer()
        self.combo_capture = None
        capture.destroy()
        self.keyboard_capture_message = None
        self.set_keyboard_highlight(None)
        self.keyboard_capture_dialog = None
        self.capture_ended = time.monotonic()
        self.active_app_dialog = previous_dialog
        if action not in (APP_ACTION, MOUSE_KEYS) and getattr(self, "remap_status", None) is not None:
            self.remap_status.set_text(self.REMAP_HINT)      # o botão já mostra o novo valor (0.11.0)

    def _pad_row_text(self, key):
        return (pad_shortcut_text(self.remap_draft, self.pad_combo_draft) if key == "home"
                else friendly_button_label(self.remap_draft[key]))

    def _refresh_pad_shortcut_button(self):
        """A linha do atalho global do controle mostra HOME + SELECT + START com o rascunho atual."""
        button = self.remap_capture_buttons.get("home")
        if button is not None:
            button.set_label(pad_shortcut_text(self.remap_draft, self.pad_combo_draft))
