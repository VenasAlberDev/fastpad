"""Programas instalados (.desktop), lidos pelo Gio, para o `AppIconFinder`."""
from __future__ import annotations


def read_installed_programs(visible_only=False):
    """(nome, executável, ícone ou None) de cada programa; `visible_only` deixa só os que o menu mostra."""
    from gi.repository import Gio
    for info in Gio.AppInfo.get_all():
        if visible_only and not info.should_show():
            continue
        yield info.get_name(), info.get_executable(), info.get_icon()
