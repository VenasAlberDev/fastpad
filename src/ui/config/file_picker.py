"""Escolha de um arquivo pelas pastas, numa lista própria: a do GTK não responde ao controle."""
from __future__ import annotations

import logging
from pathlib import Path

from i18n import _
from ui.components.dialog import Dialog
from ui.components.table import Column, Table
from ui.config.icon_picker import read_folder
from ui.gtk import Gtk, Pango

LOG = logging.getLogger("fastpad.config")


class FilePicker(Dialog):
    """`selected` é o arquivo escolhido (`Path`), válido com a resposta ACCEPT. Abre em `folder`."""

    def __init__(self, parent, title, folder, track=None):
        super().__init__(parent, title, (820, 640), ((_("Cancel"), Gtk.ResponseType.CANCEL),), track=track)
        self.selected = None
        self.entries = []               # (caminho, é pasta) de cada linha
        area = self.get_content_area()
        self.place = Gtk.Label(xalign=0)
        self.place.set_ellipsize(Pango.EllipsizeMode.START)
        area.pack_start(self.place, False, False, 0)
        self.model = Gtk.ListStore(str, str)
        self.table = Table(self.model, (Column(_("Name"), 0), Column(_("Type"), 1, 140)), self.open_row)
        area.pack_start(self.table.scroller, True, True, 0)
        if not self.show_folder(folder):
            self.show_folder(Path.home())

    def open_row(self, index):
        path, is_folder = self.entries[index]
        if is_folder:
            self.show_folder(path)
            return
        self.selected = path
        self.response(Gtk.ResponseType.ACCEPT)

    def show_folder(self, folder):
        """Mostra a pasta, com a linha de onde se veio escolhida. Se não puder lê-la, avisa e fica onde está (False)."""
        try:
            folders, files = read_folder(folder, every_file=True)
        except OSError as exc:
            LOG.info("Folder not read in the file picker: %s", exc)
            self.place.set_text(_("Could not open {folder}: {error}").format(folder=folder, error=exc.strerror))
            return False
        came_from = self.folder if self.entries else None
        self.folder = folder
        rows = [(folder.parent, True, _("Parent folder"))] if folder.parent != folder else []
        rows += [(path, True, path.name) for path in folders] + [(path, False, path.name) for path in files]
        self.entries = [(path, is_folder) for path, is_folder, _name in rows]
        self.model.clear()
        for _path, is_folder, name in rows:
            self.model.append((name, _("Folder") if is_folder else _("File")))
        self.place.set_text(str(folder) if files else f"{folder}  " + _("(no file in this folder)"))
        if rows:
            row = next((index for index, (path, _is_folder) in enumerate(self.entries)
                        if index and path == came_from), 0)
            self.table.set_cursor(Gtk.TreePath.new_from_indices([row]))
        self.table.grab_focus()
        return True
