"""Janela de ajuda."""
from __future__ import annotations

from devices.identity import ecodes
from i18n import _
from input import keyboard as keyboard_mapping
from ui import hints
from ui.common.button_labels import friendly_button_label
from ui.common.dialogs import UI_GAP_L, UI_GAP_M, UI_GAP_S
from ui.components.dialog import Dialog
from ui.gtk import Gtk


class HelpDialogMixin:
    def current_help_text(self):
        """Texto da Ajuda no modo de entrada atual (teclado/mouse ou controle)."""
        return hints.help_text(self.input_tracker.mode, self.button_mapping, ecodes)

    def build_help_dialog(self):
        """Ajuda no tema do app (fundo escuro, texto claro de alto contraste), com teclado e controle."""
        dialog = Dialog(self.win, _("Help"), (720, -1), ((_("Close"), Gtk.ResponseType.CLOSE),),
                        track=self._track_navigation_window)
        content = dialog.get_content_area()
        title = Gtk.Label(label=_("FastPad Help"), xalign=0)
        title.get_style_context().add_class("settings-title")
        content.pack_start(title, False, False, 0)
        intro = Gtk.Label(label=self.current_help_text(), xalign=0)
        intro.set_line_wrap(True)
        intro.set_max_width_chars(80)
        intro.get_style_context().add_class("help-text")
        content.pack_start(intro, False, False, 0)
        columns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_L)
        columns.set_homogeneous(True)
        pad = self.button_mapping
        pad_rows = [
            (_("Confirm"), friendly_button_label(pad["confirm"])), (_("Back"), friendly_button_label(pad["back"])),
            (_("Close application"), friendly_button_label(pad["close"])),
            (_("Edit launcher entry"), friendly_button_label(pad["edit"])),
            (_("Settings"), friendly_button_label(pad["select"])), (_("Launch"), friendly_button_label(pad["start"])),
            (_("Global shortcut"), f"{friendly_button_label(pad['home'])} + {friendly_button_label(pad['select'])} + {friendly_button_label(pad['start'])}"),
        ]
        kb = self.keyboard_mapping
        kb_rows = [(label, keyboard_mapping.key_label(kb[action])) for action, label in keyboard_mapping.keyboard_actions()]
        kb_rows.append((_("Global shortcut"), self.hotkey_text(self.current_hotkey())))
        for heading, rows in ((_("Keyboard"), kb_rows), (_("Controller"), pad_rows)):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_S)
            head = Gtk.Label(label=heading, xalign=0)
            head.get_style_context().add_class("help-heading")
            card.pack_start(head, False, False, 0)
            grid = Gtk.Grid(column_spacing=UI_GAP_M, row_spacing=UI_GAP_S)
            for index, (action_label, key_text) in enumerate(rows):
                name = Gtk.Label(label=action_label, xalign=0)
                name.set_hexpand(True)
                name.get_style_context().add_class("help-text")
                cap = Gtk.Label(label=key_text)
                cap.set_halign(Gtk.Align.END)
                cap.get_style_context().add_class("help-key")
                grid.attach(name, 0, index, 1, 1)
                grid.attach(cap, 1, index, 1, 1)
            card.pack_start(grid, False, False, 0)
            columns.pack_start(card, True, True, 0)
        content.pack_start(columns, False, False, 0)
        hint = Gtk.Label(label=_("The keys and the buttons can be changed in Remap."), xalign=0)
        hint.get_style_context().add_class("help-text")
        content.pack_start(hint, False, False, 0)
        return dialog

    def show_help(self, *_args):
        dialog = self.build_help_dialog()
        dialog.connect("key-press-event", self.on_keyboard_key)
        dialog.show_all()
        dialog.run()
        dialog.destroy()
