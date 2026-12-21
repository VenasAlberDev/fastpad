"""Widgets próprios usados pelas telas."""
from __future__ import annotations

from app_info import APP_VERSION
from ..gtk import Gtk


def version_label():
    """Versão do programa para o canto inferior esquerdo das janelas; o texto vem de `app_info.py`."""
    label = Gtk.Label(label=f"v{APP_VERSION}")
    label.get_style_context().add_class("app-version")
    label.set_halign(Gtk.Align.START)
    label.set_valign(Gtk.Align.END)
    return label
