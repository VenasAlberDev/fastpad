"""GTK 3 e GDK 3 fixados num só lugar; os módulos de tela importam daqui.

O GDK tem de ser fixado antes: só `Gtk` 3 não impede que um GDK 4 já carregado vença.
"""
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango, PangoCairo  # noqa: E402
try:                                    # o menu do Cinnamon: só existe onde ele está instalado
    gi.require_version("CMenu", "3.0")
    from gi.repository import CMenu     # noqa: E402
except (ImportError, ValueError):
    CMenu = None

__all__ = ["CMenu", "Gdk", "GdkPixbuf", "Gio", "GLib", "GObject", "Gtk", "Pango", "PangoCairo"]
