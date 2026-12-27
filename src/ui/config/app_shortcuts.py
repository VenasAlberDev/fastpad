"""Atalho próprio de um aplicativo no "Configurar iniciador": escolher, remover e conferir conflitos."""
from __future__ import annotations

from devices.identity import ecodes
from i18n import _
from input import app_shortcuts, keyboard as keyboard_mapping
from input.mouse import TOGGLE_COMBO
from launcher.rules import global_shortcut_home_codes
from system.desktop import shortcuts as key_shortcuts
from system.system_setup import SHORTCUT
from ui.common.button_labels import friendly_button_label
from ui.components.shortcut_field import ShortcutField
from ui.gtk import Gdk, GLib

# Nas capturas, no lugar da função ("home", "confirm"...): o atalho de um aplicativo, a combinação do modo mouse e as
# teclas que um botão aperta nele.
APP_ACTION, MOUSE_COMBO, MOUSE_KEYS, MOUSE_RULE_COMBO = "app", "mouse-combo", "mouse-keys", "mouse-rule-combo"
NO_SHORTCUT = _("NONE")


class AppShortcutsMixin:
    app_shortcut_draft = None       # o do iniciador aberto: {"keys", "buttons", "others", "refresh"}

    def app_shortcut_rows(self, skip=None):
        """(nome, teclas, botões) de cada aplicativo da lista, menos o da posição `skip`."""
        return [(row[0], row[7]["shortcut_keys"], row[7]["shortcut_buttons"])
                for index, row in enumerate(self.store) if index != skip]

    def app_keys_text(self, codes):
        if not codes:
            return NO_SHORTCUT
        parts = [group for group, pair in keyboard_mapping.MODIFIER_GROUPS if any(code in pair for code in codes)]
        for code in keyboard_mapping.combo_ordinary_keys(codes):
            parts.append(keyboard_mapping.hotkey_label(code, self.gdk_name_for_evdev_code(code), ecodes))
        return " + ".join(parts)

    @staticmethod
    def app_buttons_text(codes):
        return " + ".join(friendly_button_label(code) for code in codes) or NO_SHORTCUT

    # --- conflitos ---------------------------------------------------------------------------------
    def _global_keys(self):
        hotkey = self.current_hotkey()
        if keyboard_mapping.is_real_combo(hotkey["combo"]):
            return hotkey["combo"]
        return [hotkey["code"]] if hotkey["code"] else []

    def _global_button_sets(self):
        """(botões, apelidos do HOME) do atalho global em cada perfil de controle."""
        mappings = [self.button_mapping, self.button_profile(""),
                    *(self.button_profile(identity) for identity in self.data.get("button_mappings") or {})]
        return [(self.launcher_pad_combo or [mapping["home"], mapping["select"], mapping["start"]],
                 global_shortcut_home_codes(mapping)) for mapping in mappings]

    def app_keys_error(self, codes, others):
        """Por que essas teclas não servem de atalho para um aplicativo; None se servem."""
        ordinary = keyboard_mapping.combo_ordinary_keys(codes)
        if not ordinary:
            return _("Modifier keys (Shift, Ctrl, Alt, Super...) cannot be used alone.")
        if len(codes) > keyboard_mapping.MAX_COMBO_KEYS:
            return _("Use at most {count} keys in the combination.").format(count=keyboard_mapping.MAX_COMBO_KEYS)
        modifiers = {group for group, pair in keyboard_mapping.MODIFIER_GROUPS if any(c in pair for c in codes)}
        if modifiers <= {"SHIFT"}:              # Shift + letra também é digitação (maiúsculas)
            names = [self.gdk_name_for_evdev_code(code) for code in ordinary]
            if any(name and Gdk.keyval_to_unicode(Gdk.keyval_from_name(name)) for name in names):
                return _("This key is used for typing. Hold Ctrl, Alt or Super with it.")
        if len(codes) == 1:
            name = self.gdk_name_for_evdev_code(codes[0])
            error = keyboard_mapping.validate_global_hotkey(self.keyboard_mapping, name) if name else None
            if error:
                return error
        if app_shortcuts.clashes_with_global(codes, self._global_keys()):
            return _("These keys clash with the global shortcut, which opens the Launcher.")
        for name, keys, _buttons in others:
            if app_shortcuts.keys_clash(codes, keys):
                return _("These keys clash with the shortcut of “{name}” ({keys}).").format(
                    name=name, keys=self.app_keys_text(keys))
        return None

    def app_buttons_error(self, codes, others):
        """Por que esses botões não servem de atalho para um aplicativo; None se servem."""
        if len(codes) < 2:
            return _("Use at least two buttons at the same time. Release everything and try again.")
        for combo, homes in self._global_button_sets():
            if app_shortcuts.buttons_clash(codes, combo, homes):
                return _("These buttons clash with the global shortcut, which opens the Launcher.")
        homes = global_shortcut_home_codes(self.button_mapping)
        if app_shortcuts.buttons_clash(codes, self.mouse_combo or TOGGLE_COMBO, homes):
            return _("These buttons clash with the mouse mode combination.")
        for name, _keys, buttons in others:
            if app_shortcuts.buttons_clash(codes, buttons, homes):
                return _("These buttons clash with the shortcut of “{name}” ({buttons}).").format(
                    name=name, buttons=self.app_buttons_text(buttons))
        return None

    def global_keys_conflict(self, codes):
        """Aviso se o atalho global `codes` se confunde com o de um aplicativo; None se está livre."""
        for name, keys, _buttons in self.app_shortcut_rows():
            if app_shortcuts.clashes_with_global(keys, codes):
                return _("This global shortcut clashes with the one of “{name}” ({keys}).").format(
                    name=name, keys=self.app_keys_text(keys))
        return None

    def global_buttons_conflict(self, mapping, combo):
        codes = combo or [mapping["home"], mapping["select"], mapping["start"]]
        if app_shortcuts.buttons_clash(codes, self.mouse_combo or TOGGLE_COMBO, global_shortcut_home_codes(mapping)):
            return _("The controller global shortcut clashes with the mouse mode combination.")
        for name, _keys, buttons in self.app_shortcut_rows():
            if app_shortcuts.buttons_clash(codes, buttons, global_shortcut_home_codes(mapping)):
                return _("The controller global shortcut clashes with the one of “{name}” ({buttons}).").format(
                    name=name, buttons=self.app_buttons_text(buttons))
        return None

    def system_shortcut_warning(self, codes):
        return key_shortcuts.find_conflict(codes, self.shortcut_key_name, self.desktop.shortcuts()) if codes else None

    # --- capturas ----------------------------------------------------------------------------------
    def apply_app_keys_capture(self, codes):
        """Guarda as teclas capturadas no rascunho do iniciador. Devolve o motivo da recusa ou None."""
        draft = self.app_shortcut_draft
        error = self.app_keys_error(codes, draft["others"])
        if error is None:
            draft["keys"] = list(codes)
            draft["refresh"]()
        return error

    def apply_app_buttons_capture(self, codes):
        draft = self.app_shortcut_draft
        error = self.app_buttons_error(codes, draft["others"])
        if error is None:
            draft["buttons"] = list(codes)
            draft["refresh"]()
        return error

    # --- tela --------------------------------------------------------------------------------------
    def build_app_shortcuts(self, details):
        """Um campo só, do modo em uso (teclas ou botões); o outro atalho continua guardado.

        Devolve (conteúdo, rascunho, widgets da linha).
        """
        draft = {"keys": list(details.get("shortcut_keys") or []),
                 "buttons": list(details.get("shortcut_buttons") or []),
                 "others": list(details.get("other_shortcuts") or [])}

        def shown():
            return "keys" if self.keyboard_mouse_active else "buttons"

        def refresh():
            keyboard = shown() == "keys"
            conflict = self.system_shortcut_warning(draft["keys"]) if keyboard else None
            field.show_shortcut(
                _("Keyboard shortcut") if keyboard else _("Controller shortcut"),
                self.app_keys_text(draft["keys"]) if keyboard else self.app_buttons_text(draft["buttons"]),
                can_clear=bool(draft[shown()]), warning=_("Warning: {message}").format(message=conflict) if conflict else "")
            reason = self.setup_reason(SHORTCUT) if keyboard else None
            field.choose.set_sensitive(reason is None)
            notice.show_reason(reason)

        def capture(_button):
            (self._begin_keyboard_capture if shown() == "keys" else self._begin_button_capture)(APP_ACTION)

        def clear(_button):
            draft[shown()] = []
            refresh()

        field = ShortcutField(capture, clear)
        notice = self.setup_notice(SHORTCUT, lambda: self.active_app_dialog)
        field.pack_start(notice, False, False, 0)
        draft["refresh"] = refresh
        draft["parts"] = {"title": field.title, "choose": field.choose, "clear": field.clear, "warning": field.warning}
        refresh()
        return field, draft, [field.choose, field.clear, notice.button]

    def refresh_app_shortcut(self):
        """O modo de entrada mudou: o iniciador aberto passa a mostrar o outro atalho."""
        if self.app_shortcut_draft is not None:
            self.app_shortcut_draft["refresh"]()
        return GLib.SOURCE_REMOVE
