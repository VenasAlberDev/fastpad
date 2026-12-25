"""Seção "Categorias do menu rápido": criar, editar, ordenar, ocultar e remover."""
from __future__ import annotations

import uuid

from config.schema import normalize_categories
from i18n import _
from launcher.categories import EVERY, LAUNCHERS
from ui.common.dialogs import UI_GAP_S, UI_GAP_XS
from ui.common.tab_icons import available_tab_icons, tab_image
from ui.components.button import Button
from ui.components.dialog import Dialog, MessageDialog
from ui.components.section import Section
from ui.components.text_field import TextField
from ui.config.category_table import CategoryTable
from ui.gtk import Gtk


class CategoriesSectionMixin:
    ICON_COLUMNS = 9

    def _build_categories_section(self, root):
        self.categories_section = Section(_("Quick menu categories"))
        root.pack_start(self.categories_section, False, False, 0)
        self.category_table = CategoryTable(self.add_category, self.toggle_category, self.edit_category, self.move_category,
                                            self.remove_category)
        hidden = self.data.get("hidden_categories") or ()
        self.category_table.append(EVERY, _("All"), shown=EVERY not in hidden, fixed=True)
        for each in normalize_categories(self.data.get("launcher_tabs")):
            self.category_table.append(each["id"], each["name"], each["icon"], each["id"] not in hidden)
        self._forward_wheel_to_page(self.category_table.scroller)
        self.categories_section.pack_start(self.category_table, False, False, 0)
        self.categories_section.pack_start(self.category_table.hint, False, False, 0)

    def category_choices(self):
        """[(identificador, nome mostrado)] para o editor do aplicativo; vazia se nenhuma foi criada."""
        found = [("" if row.identifier == LAUNCHERS else row.identifier, row.name) for row in self.category_table.created]
        return [("", _("No category")), *found] if found and "" not in dict(found) else found

    def refresh_category_counts(self):
        chosen = [app[7].get("tab") for app in self.store]
        for row in self.category_table.rows:
            count = len(chosen) if row.identifier == EVERY else sum((tab or LAUNCHERS) == row.identifier for tab in chosen)
            row.count_label.set_text(str(count))

    def collect_categories(self):
        return [{"id": row.identifier, "name": row.name, "icon": row.icon} for row in self.category_table.created]

    def collect_hidden_categories(self):
        return [row.identifier for row in self.category_table.rows if not row.shown]

    def _only_hides(self, row):
        """As que vêm com o FastPad: avisa e devolve True."""
        if row.fixed:
            self.status.set_text(_("“{name}” comes with FastPad: it can only be hidden.").format(name=row.name))
        return row.fixed

    def toggle_category(self, row):
        row.set_shown(not row.shown)
        self.status.set_text((_("“{name}” appears in the Launcher.") if row.shown
                              else _("“{name}” is hidden in the Launcher.")).format(name=row.name))
        self.update_table_hint()

    def add_category(self):
        result = self.category_dialog("", "")
        if result is None:
            return
        row = self.category_table.append(uuid.uuid4().hex[:8], result["name"], result["icon"])
        self.category_table.reveal(row)
        self.refresh_category_counts()
        self.status.set_text(_("Category added. Edit an application to put it there."))

    def edit_category(self, row):
        if self._only_hides(row):
            return
        result = self.category_dialog(row.name, row.icon)
        if result is None:
            return
        row.name_label.set_text(result["name"])
        row.icon = result["icon"]
        self.status.set_text(_("Category updated."))

    def move_category(self, row, step):
        self.category_table.move(row, step)

    def remove_category(self, row):
        if self._only_hides(row):
            return
        response = MessageDialog(
            self.win, _("Remove the category “{name}”?").format(name=row.name),
            _("Its applications stay in the quick menu, in “All”."),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Remove"), Gtk.ResponseType.OK)),
            self._track_navigation_window, Gtk.MessageType.QUESTION).ask()
        if response != Gtk.ResponseType.OK:
            self.status.set_text(_("Removal canceled."))
            return
        for app in self.store:
            if app[7].get("tab") == row.identifier:
                app[7] = {**app[7], "tab": ""}
        self.category_table.remove_row(row)
        self.refresh_category_counts()
        self.status.set_text(_("Category removed. Use Open Launcher or Exit to save."))

    def build_category_dialog(self, name, icon):
        """Monta (sem executar) o diálogo de uma categoria: nome e ícone."""
        dialog = Dialog(self.win, _("Configure category"), (680, 480),
                        ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Save"), Gtk.ResponseType.OK)),
                        track=self._track_navigation_window)
        area = dialog.get_content_area()
        group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
        group.pack_start(Gtk.Label(label=_("Category name"), xalign=0), False, False, 0)
        dialog.name_field = TextField(name, _("Games, Videos..."),
                                      lambda field: self.open_virtual_keyboard(field, dialog))
        group.pack_start(dialog.name_field, False, False, 0)
        area.pack_start(group, False, False, 0)

        area.pack_start(Gtk.Label(label=_("Icon (the first one is the initial of the name)"), xalign=0),
                        False, False, 0)
        grid = Gtk.Grid(column_spacing=UI_GAP_S, row_spacing=UI_GAP_S)
        grid.set_column_homogeneous(True)
        dialog.icon_buttons = {}

        def choose(chosen):
            dialog.icon = chosen
            for each, button in dialog.icon_buttons.items():
                context = button.get_style_context()
                (context.add_class if each == chosen else context.remove_class)("current")

        for index, each in enumerate(("", *available_tab_icons())):
            button = Button(on_click=lambda _button, chosen=each: choose(chosen), style="icon-cell", size=(-1, 52))
            button.add(tab_image(each, name or "A", 24))
            grid.attach(button, index % self.ICON_COLUMNS, index // self.ICON_COLUMNS, 1, 1)
            dialog.icon_buttons[each] = button
        initial = dialog.icon_buttons[""].get_child()
        dialog.name_field.connect("changed", lambda field: initial.set_text((field.get_text().strip() or "A")[0].upper()))
        choose(icon)                    # o que não está neste tema fica gravado, sem marca, até se escolher outro
        area.pack_start(grid, False, False, 0)
        return dialog

    def category_dialog(self, name, icon):
        """Mostra o diálogo; devolve {"name", "icon"} ou None."""
        dialog = self.build_category_dialog(name, icon)
        dialog.connect("key-press-event", self.on_keyboard_key)

        def current():
            return {"name": dialog.name_field.get_text().strip(), "icon": dialog.icon}
        self.watch_unsaved(dialog, current)
        dialog.show_all()
        dialog.name_field.grab_focus()
        result = None
        while result is None and dialog.run() == Gtk.ResponseType.OK:
            if current()["name"]:
                result = current()
            else:
                MessageDialog(dialog, _("Fill in the category name."), track=self._track_navigation_window).ask()
                dialog.name_field.grab_focus()
        dialog.destroy()
        return result
