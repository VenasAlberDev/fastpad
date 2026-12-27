"""Programas instalados (.desktop): pelo Gio, e pelo menu do Mint, com as categorias dele."""
from __future__ import annotations

import locale
import logging
import os

from launcher import catalog

LOG = logging.getLogger("fastpad")
MENU_FILE = "cinnamon-applications.menu"


def read_installed_programs(visible_only=False):
    """(nome, executável, ícone ou None, identificador, classe das janelas) de cada programa; `visible_only` deixa só os que o menu mostra."""
    from gi.repository import Gio
    for info in Gio.AppInfo.get_all():
        if visible_only and not info.should_show():
            continue
        yield (info.get_name(), info.get_executable(), info.get_icon(), (info.get_id() or "").removesuffix(".desktop"),
               info.get_startup_wm_class())


def _split(command_line):
    """Em argumentos, como o sistema faz ao abrir o programa: o `shlex` deixa a barra de um `\\$` entre aspas."""
    from ui.gtk import GLib
    try:
        return GLib.shell_parse_argv(command_line)[1]
    except GLib.Error as exc:
        raise ValueError(str(exc)) from exc


def _program(info):
    """O programa do Gio como `catalog.Program`, ou None se o comando não serve."""
    folder = info.get_string("Path") or ""
    name = (info.get_name() or "").strip()
    command = catalog.command_from_desktop(
        info.get_commandline(), info.get_boolean("Terminal"), folder if os.path.isdir(folder) else "",
        name=name, icon=info.get_string("Icon") or "", path=info.get_filename() or "", split=_split)
    if not command or not name:
        return None
    return catalog.Program(info.get_id(), catalog.quick_menu_app(name, command), info.get_icon())


def _directory_ids(directory, menu):
    """Identificadores dos programas de uma pasta do menu, com as pastas de dentro dela."""
    found, items = [], directory.iter()
    while (kind := items.next()) != menu.TreeItemType.INVALID:
        if kind == menu.TreeItemType.ENTRY:
            # O menu do Mint acrescenta ":flatpak" ao identificador dos Flatpaks.
            found.append(items.get_entry().get_desktop_file_id().partition(":")[0])
        elif kind == menu.TreeItemType.DIRECTORY:
            found.extend(_directory_ids(items.get_directory(), menu))
    return found


def _mint_categories(programs):
    """As categorias do menu do Mint, ou None sem ele (outro desktop)."""
    from ui.gtk import CMenu
    if CMenu is None:
        return None
    try:
        tree = CMenu.Tree.new(MENU_FILE, CMenu.TreeFlags.NONE)
        if not tree.load_sync():
            return None
        found, items = [], tree.get_root_directory().iter()
        while (kind := items.next()) != CMenu.TreeItemType.INVALID:
            if kind != CMenu.TreeItemType.DIRECTORY:
                continue
            directory = items.get_directory()
            ids = dict.fromkeys(_directory_ids(directory, CMenu))
            found.append(catalog.Category(directory.get_menu_id(), directory.get_name(), directory.get_icon(),
                                          [programs[each] for each in ids if each in programs]))
        return found
    except Exception:
        LOG.warning("Could not read the Cinnamon menu; using the categories each program declares", exc_info=True)
        return None


def read_menu():
    """[`catalog.Category`] do menu do sistema, lido agora: um programa instalado há pouco já aparece."""
    from gi.repository import Gio
    declared = {}
    for info in Gio.AppInfo.get_all():
        program = _program(info) if info.should_show() else None
        if program is not None:
            declared[program.id] = (program, info.get_categories())
    programs = {key: program for key, (program, _categories) in declared.items()}
    catalog.mark_shared(programs.values())
    categories = _mint_categories(programs)
    if not categories:
        categories = catalog.group_by_declared(declared.values())
    return catalog.arrange(categories, programs.values(), lambda name: locale.strxfrm(name.casefold()))
