"""Seção "Botões e ações": o que cada botão ou tecla faz no modo atual."""
from __future__ import annotations

from i18n import _
from input import keyboard as keyboard_mapping, mode as inputmode
from system.system_setup import SHORTCUT
from ui.common.button_labels import friendly_button_label, pad_shortcut_text
from ui.common.dialogs import UI_GAP_M, UI_GAP_S
from ui.components.button import Button
from ui.components.section import Section
from ui.gtk import GLib, Gtk


class ActionsSectionMixin:
    def _build_actions_section(self, root):
        """Grade "Botões e ações", que leva ao Remapear."""
        self.remap_button = Button(_("Remap"), lambda _button: self.open_remap_dialog(), style="settings-top-action")
        self.remap_button.set_halign(Gtk.Align.END)
        self.button_actions_section = Section(_("Buttons and actions"), corner=self.remap_button)
        self.button_action_key_labels = {}
        self.button_action_widgets = {}
        # Grade fixa de 3 colunas, com as setas em "T" invertido como num teclado:
        #   [Voltar][ ↑ ][Confirmar]
        #   [  ←   ][ ↓ ][   →     ]
        # "Parte do atalho (HOME)" e "Iniciar app (START)" saíram da grade (ficam em Remapear).
        button_actions = [
            ("dpad_up", "↑", _("Up"), (0, 1)),
            ("back", "B", _("Back"), (0, 0)), ("confirm", "A", _("Confirm"), (0, 2)),
            ("dpad_left", "←", _("Left"), (1, 0)), ("dpad_down", "↓", _("Down"), (1, 1)),
            ("dpad_right", "→", _("Right"), (1, 2)),
            ("close", "X", _("Close app"), (2, 0)), ("edit", "Y", _("Edit"), (2, 1)),
            ("select", "SELECT", _("Settings"), (2, 2)),
            ("launcher_shortcut", "HOME + SELECT + START", _("Global Shortcut"), (3, 0)),
        ]
        self.button_action_cells = {k: pos for k, _sym, _text, pos in button_actions}
        self.button_action_columns = 3
        action_grid = Gtk.Grid(column_spacing=UI_GAP_M, row_spacing=UI_GAP_M)
        action_grid.set_column_homogeneous(False)
        self.button_action_grid = action_grid
        for mapping_key, _symbol, action_text, (row_index, column_index) in button_actions:
            if mapping_key == "launcher_shortcut":
                key_button = Button(
                    "HOME + SELECT + START",
                    lambda _button: self.open_remap_dialog(focus_function="launcher_shortcut"),
                    style="keymap-key", size=(190, 38), tooltip=_("Launcher global shortcut (click to remap)"))
                self.launcher_hotkey_button = key_button
            else:
                key_button = Button(
                    friendly_button_label(self.button_mapping[mapping_key]),
                    lambda _button, key=mapping_key: self.open_remap_dialog(focus_function=key),
                    style="keymap-key", size=(112, 38))
            description = Gtk.Label(label=action_text, xalign=0)
            description.set_line_wrap(True)
            item = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
            item.pack_start(key_button, False, False, 0)
            item.pack_start(description, True, True, 0)
            self.button_action_widgets[mapping_key] = item
            self.button_action_key_labels[mapping_key] = key_button
            span = 3 if mapping_key == "launcher_shortcut" else 1   # o botão largo não deforma as colunas
            if span > 1:
                item.set_halign(Gtk.Align.START)
            action_grid.attach(item, column_index, row_index, span, 1)
        self.button_actions_section.pack_start(action_grid, False, False, 0)
        self.shortcut_notice = self.setup_notice(SHORTCUT)
        self.button_actions_section.pack_start(self.shortcut_notice, False, False, 0)
        # Start in keyboard/mouse mode: do not leave gamepad-only labels visible
        # until the first pointer or keyboard event happens.
        self.keyboard_mouse_active = True
        if self.requested_input_mode == inputmode.GAMEPAD:
            # Aberto pelo controle (engrenagem/Select no Launcher): legendas do controle desde o início.
            self.hide_pointer_from_controller()
        self.update_button_action_labels()
        self._apply_tooltip_policy()
        action_grid.show_all()
        root.pack_start(self.button_actions_section, False, False, 0)

    def update_button_action_labels(self):
        """Aplica as legendas do modo atual. Só toca nos botões cujo texto mudou: Gtk.Button.set_label
        recria o rótulo-filho e re-layouta o conteúdo rolável, então chamá-lo a cada movimento do
        mouse (como fazia a versão anterior) causava relayout contínuo durante a rolagem."""
        keyboard_mode = bool(getattr(self, "keyboard_mouse_active", True))
        # As teclas exibidas são as DEFINIDAS (keyboard_mapping) — as mesmas que o Launcher executa.
        keyboard_labels = {
            key: keyboard_mapping.key_label(self.keyboard_mapping[action])
            for key, action in keyboard_mapping.GRID_TO_KEYBOARD_ACTION.items()
        }
        for key, label in getattr(self, "button_action_key_labels", {}).items():
            if key == "launcher_shortcut":
                text = self.hotkey_text(self.current_hotkey()) if keyboard_mode else pad_shortcut_text(
                    self.button_mapping, self.launcher_pad_combo)
            else:
                text = keyboard_labels.get(key, "") if keyboard_mode else friendly_button_label(self.button_mapping.get(key))
            if self._shown_action_labels.get(key) != text:
                self._shown_action_labels[key] = text
                label.set_label(text)
        # Só o do teclado depende da permissão: com o controle, o mesmo botão mostra o atalho dele, que funciona.
        reason = self.setup_reason(SHORTCUT) if keyboard_mode else None
        self.launcher_hotkey_button.set_sensitive(reason is None)
        self.shortcut_notice.show_reason(reason)
        self.update_table_hint()
        return GLib.SOURCE_REMOVE
