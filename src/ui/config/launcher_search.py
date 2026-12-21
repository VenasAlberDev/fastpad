"""Janela "Buscar launchers": mostra os launchers instalados; só entra na lista o que for marcado.

Sem botão na tela desde a 1.0.0-beta.8; a função fica guardada até ter um novo lugar (docs/features/buscar-launchers.md).
"""
from __future__ import annotations

from i18n import _
from system.installed_launchers import installed_launchers, program_of
from ui.common.dialogs import UI_GAP_S
from ui.components.check_option import CheckOption
from ui.components.dialog import Dialog
from ui.gtk import Gtk


class LauncherSearchMixin:
    def build_launcher_search(self, found):
        """Monta (sem executar) a janela. `dialog.choices` = [(caixa, launcher)] do que ainda dá para adicionar."""
        dialog = Dialog(
            self.win, _("Find launchers"), (560, -1),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Add"), Gtk.ResponseType.OK)),
            track=self._track_navigation_window)
        cancel, add = dialog.buttons
        box = dialog.get_content_area()
        present = {program_of(row[1]) for row in self.store}
        dialog.choices = []

        def refresh(*_):
            add.set_sensitive(any(check.get_active() for check, _item in dialog.choices))

        hint = Gtk.Label(xalign=0)
        hint.set_line_wrap(True)
        box.pack_start(hint, False, False, 0)
        options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_S)
        box.pack_start(options, False, False, 0)
        listed = [item["name"] for item in found if program_of(item["command"]) in present]
        for item in found:
            if item["name"] in listed:
                continue
            check = CheckOption(item["name"], on_toggle=refresh)
            options.pack_start(check, False, False, 0)
            dialog.choices.append((check, item))
        if listed:
            note = Gtk.Label(label=_("Already in the list: {names}.").format(names=", ".join(listed)), xalign=0)
            note.get_style_context().add_class("help-text")
            note.set_line_wrap(True)
            box.pack_start(note, False, False, 0)
        dialog.listed = listed
        if dialog.choices:
            hint.set_text(_("Check the ones that should go into the application list."))
        elif listed:
            hint.set_text(_("No other known launcher was found."))
        else:
            hint.set_text(_("No known launcher was found.\nSearched for: Steam, Heroic, Lutris, Bottles, "
                            "RetroArch and ES-DE. Use “Add option” for the others."))
        refresh()
        dialog.focus_widgets = [*(check for check, _item in dialog.choices), cancel, add]
        return dialog

    def search_launchers(self, *_):
        dialog = self.build_launcher_search(installed_launchers())
        self.active_app_dialog = dialog
        dialog.connect("key-press-event", self.on_keyboard_key)
        dialog.show_all()
        dialog.focus_widgets[0].grab_focus()
        response = dialog.run()
        chosen = [item for check, item in dialog.choices if check.get_active()]
        dialog.destroy()
        self.active_app_dialog = None
        if response == Gtk.ResponseType.OK and chosen:
            self.add_launchers(chosen)

    def add_launchers(self, chosen):
        for item in chosen:
            names = {row[0] for row in self.store}
            name, number = item["name"], 2
            while name in names:                # a opção inicial é guardada pelo nome: não pode repetir
                name, number = f"{item['name']} ({number})", number + 1
            self._apply_app_dialog_values(None, {
                **item, "name": name, "icon": "", "autostart_on_connect": False, "autostart_devices": []})
        self.status.set_text(_("Launcher added.") if len(chosen) == 1
                             else _("{count} launchers added.").format(count=len(chosen)))
