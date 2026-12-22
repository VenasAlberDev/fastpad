"""GTK 3 e GDK 3 fixados num só lugar; os módulos de tela importam daqui.

O GDK tem de ser fixado antes: só `Gtk` 3 não impede que um GDK 4 já carregado vença.
"""
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango, PangoCairo  # noqa: E402

__all__ = ["Gdk", "GdkPixbuf", "Gio", "GLib", "GObject", "Gtk", "Pango", "PangoCairo"]
