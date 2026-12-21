"""Identidade do aplicativo para o gerenciador de janelas: ícone de controle e nome/classe (0.10.17).

Sem isto as janelas não tinham ícone próprio nem WM_CLASS ligado ao arquivo .desktop, e o
Cinnamon mostrava um ícone genérico (engrenagem branca) na barra de tarefas.
"""
from __future__ import annotations

from app_info import APP_NAME
from paths import source_tree_icon_root

ICON_NAME = "fastpad"
# Nomes de programa (viram o WM_CLASS) — devem coincidir com StartupWMClass dos .desktop.
PROGRAM_MONITOR = "fastpad"
PROGRAM_CONFIG = "fastpad-config"


def apply_app_identity(program_name, Gtk, GLib):
    """Define nome do programa, nome do aplicativo e ícone padrão de TODAS as janelas do processo.

    Retorna a origem do ícone ("theme", "source-tree") ou None se não foi encontrado.
    """
    GLib.set_prgname(program_name)
    GLib.set_application_name(APP_NAME)
    theme = Gtk.IconTheme.get_default()
    source = "theme"
    if not theme.has_icon(ICON_NAME):
        root = source_tree_icon_root()
        if root.is_dir():
            theme.append_search_path(str(root))
        if not theme.has_icon(ICON_NAME):
            return None
        source = "source-tree"
    Gtk.Window.set_default_icon_name(ICON_NAME)
    return source


def set_tooltips_enabled(Gtk, enabled):
    """Liga/desliga as tooltips do processo inteiro.

    No modo controle o ponteiro fica invisível mas continua sobre algum widget: sem isto o GTK
    exibia tooltips (fundo azul) "do nada". Ao desligar, esconde a que já estiver visível.
    """
    Gtk.Settings.get_default().set_property("gtk-enable-tooltips", bool(enabled))
    if not enabled:
        from ui.gtk import Gdk
        for window in Gtk.Window.list_toplevels():
            if window.get_type_hint() == Gdk.WindowTypeHint.TOOLTIP and window.get_visible():
                window.hide()
