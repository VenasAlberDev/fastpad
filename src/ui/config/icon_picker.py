"""Escolha do ícone de um aplicativo: grade para o controle, com os programas instalados ou uma pasta."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from i18n import _
from ui.common import timers
from ui.common.dialogs import UI_GAP_S
from ui.common.installed_programs import read_installed_programs
from ui.components.button import Button
from ui.components.dialog import Dialog
from ui.gtk import GdkPixbuf, GLib, Gtk, Pango

LOG = logging.getLogger("fastpad.config")


def image_suffixes():
    """Extensões que o GdkPixbuf desta máquina sabe abrir."""
    return {"." + extension.lower() for kind in GdkPixbuf.Pixbuf.get_formats() for extension in kind.get_extensions()}


def read_folder(folder, every_file=False):
    """(subpastas, imagens ou, com `every_file`, todos os arquivos) visíveis da pasta, em ordem alfabética. Levanta OSError se não puder ler."""
    suffixes, folders, images = image_suffixes(), [], []
    with os.scandir(folder) as entries:
        for entry in sorted(entries, key=lambda item: item.name.casefold()):
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                folders.append(Path(entry.path))
            elif every_file or Path(entry.name).suffix.lower() in suffixes:
                images.append(Path(entry.path))
    return folders, images


def program_icon_files():
    """(nome do programa, arquivo do ícone) dos programas do menu, em ordem alfabética e sem ícone repetido."""
    theme, seen, found = Gtk.IconTheme.get_default(), set(), []
    for name, _executable, icon, *_identifiers in read_installed_programs(visible_only=True):
        info = theme.lookup_by_gicon(icon, IconPicker.LOOKUP_SIZE, 0) if icon is not None else None
        path = info.get_filename() if info is not None else None
        if path and path not in seen:
            seen.add(path)
            found.append((name, path))
    return sorted(found, key=lambda item: item[0].casefold())


class IconPicker(Dialog):
    """`selected` é o arquivo escolhido ("" = ícone automático), válido com a resposta ACCEPT."""
    COLUMNS = 6
    ICON_SIZE = 56
    LOOKUP_SIZE = 96        # tamanho em que o Launcher desenha o ícone
    MAX_CELLS = 600         # uma pasta enorme não trava a tela

    def __init__(self, parent, current=""):
        super().__init__(parent, _("Select icon"), (820, 640), ((_("Cancel"), Gtk.ResponseType.CANCEL),))
        self.current = current
        self.selected = None
        self.cells = []
        self._pending, self._loader = [], None
        self._scroll_to_focus = False
        area = self.get_content_area()

        sources = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
        self.auto_button = Button(_("Automatic icon"), lambda *_: self.choose(""))
        self.programs_button = Button(_("Installed programs"), lambda *_: self.show_programs())
        self.files_button = Button(_("Browse file..."), lambda *_: self.show_folder(self.first_folder()))
        self.source_buttons = [self.auto_button, self.programs_button, self.files_button]
        for button in self.source_buttons:
            sources.pack_start(button, True, True, 0)
        area.pack_start(sources, False, False, 0)

        self.place = Gtk.Label(xalign=0)
        self.place.set_ellipsize(Pango.EllipsizeMode.START)
        area.pack_start(self.place, False, False, 0)
        self.grid = Gtk.Grid(column_spacing=UI_GAP_S, row_spacing=UI_GAP_S, border_width=UI_GAP_S)
        self.grid.set_column_homogeneous(True)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.add(self.grid)
        self.grid.set_focus_vadjustment(self.scroller.get_vadjustment())    # a rolagem acompanha o foco
        self.grid.connect_after("size-allocate", self._grid_placed)
        area.pack_start(self.scroller, True, True, 0)
        self.connect("destroy", lambda *_: self._stop_loading())
        self.show_programs()

    def choose(self, path):
        self.selected = path
        self.response(Gtk.ResponseType.ACCEPT)

    def first_folder(self):
        """Pasta do ícone atual, se for do usuário; senão Imagens ou a pasta pessoal."""
        home = Path.home()
        folder = Path(self.current).parent
        if self.current and folder.is_dir() and home in folder.parents:
            return folder
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        return Path(pictures) if pictures and Path(pictures).is_dir() else home

    def show_programs(self):
        cells = [(name, path, lambda path=path: self.choose(path)) for name, path in program_icon_files()]
        self._fill(_("Installed programs"), cells)

    def show_folder(self, folder, came_from=None):
        try:
            folders, images = read_folder(folder)
        except OSError as exc:
            LOG.info("Folder not read in the icon picker: %s", exc)
            self.place.set_text(_("Could not open {folder}: {error}").format(folder=folder, error=exc.strerror))
            return
        cells = []
        if folder.parent != folder:
            cells.append((_("Parent folder"), "go-up", lambda: self.show_folder(folder.parent, came_from=folder)))
        cells += [(path.name, "folder", lambda path=path: self.show_folder(path)) for path in folders]
        cells += [(path.name, str(path), lambda path=path: self.choose(str(path))) for path in images]
        note = "" if images else "  " + _("(no image in this folder)")
        focus = 1 + folders.index(came_from) if came_from in folders else None
        self._fill(f"{folder}{note}", cells, focus)

    def _fill(self, place, cells, focus=None):
        self._stop_loading()
        for child in self.grid.get_children():
            child.destroy()
        if len(cells) > self.MAX_CELLS:
            place += "  " + _("(only the first {shown} of {total})").format(shown=self.MAX_CELLS, total=len(cells))
            cells = cells[:self.MAX_CELLS]
        self.place.set_text(place)
        self.cells = []
        for index, (name, source, action) in enumerate(cells):
            button, image = self._cell(name, action)
            if source == self.current:
                button.get_style_context().add_class("current")
                focus = index if focus is None else focus
            self.grid.attach(button, index % self.COLUMNS, index // self.COLUMNS, 1, 1)
            self.cells.append(button)
            self._pending.append((image, source))
        self.grid.show_all()
        self.scroller.get_vadjustment().set_value(0)
        if self.cells:
            self.cells[min(focus or 0, len(self.cells) - 1)].grab_focus()
        else:
            self.files_button.grab_focus()
        self._scroll_to_focus = True
        self._loader = GLib.idle_add(self._load_next)

    def _grid_placed(self, *_args):
        """O foco foi dado antes de a grade ter lugar na tela: só agora dá para rolar até ele."""
        cell = self.get_focus()
        if not self._scroll_to_focus or cell not in self.cells:
            return
        self._scroll_to_focus = False
        GLib.idle_add(self._scroll_to, cell)

    def _scroll_to(self, cell):
        position = cell.translate_coordinates(self.scroller, 0, 0)
        if cell in self.cells and position is not None:
            adjustment = self.scroller.get_vadjustment()
            top = adjustment.get_value() + position[1]
            adjustment.clamp_page(top - UI_GAP_S, top + cell.get_allocated_height() + UI_GAP_S)
        return GLib.SOURCE_REMOVE

    def _cell(self, name, action):
        button = Button(on_click=lambda *_: action(), style="icon-cell", tooltip=name)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_S)
        image = Gtk.Image()
        image.set_size_request(self.ICON_SIZE, self.ICON_SIZE)
        label = Gtk.Label(label=name)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_max_width_chars(12)
        content.pack_start(image, False, False, 0)
        content.pack_start(label, False, False, 0)
        button.add(content)
        return button, image

    def _stop_loading(self):
        self._loader = timers.cancel(self._loader)
        self._pending = []

    def _load_next(self):
        """Uma imagem por vez, nas folgas do laço: a tela responde enquanto a grade se completa."""
        if not self._pending:
            self._loader = None
            return GLib.SOURCE_REMOVE
        image, source = self._pending.pop(0)
        if not source.startswith("/"):
            image.set_from_icon_name(source, Gtk.IconSize.DIALOG)
            image.set_pixel_size(self.ICON_SIZE)
            return GLib.SOURCE_CONTINUE
        try:
            image.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(
                source, self.ICON_SIZE, self.ICON_SIZE, True))
        except GLib.Error:
            image.set_from_icon_name("image-missing", Gtk.IconSize.DIALOG)
        return GLib.SOURCE_CONTINUE
