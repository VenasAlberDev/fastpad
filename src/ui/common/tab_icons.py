"""Ícones das abas do Launcher: os que se pode escolher e o desenho de cada um."""
from __future__ import annotations

from ui.gtk import Gtk

# Nomes do tema, sem o "-symbolic": desenhos de uma cor só, que seguem a cor do texto.
TAB_ICONS = (
    "applications-games", "input-gaming", "applications-multimedia", "media-playback-start", "video-display",
    "folder-music", "camera-photo", "web-browser", "mail-unread", "system-users",
    "applications-graphics", "applications-utilities", "applications-science", "applications-engineering",
    "preferences-system", "network-server", "folder", "user-home", "starred", "emblem-favorite", "face-smile", "alarm",
)


def available_tab_icons() -> tuple:
    theme = Gtk.IconTheme.get_default()
    return tuple(name for name in TAB_ICONS if theme.has_icon(f"{name}-symbolic"))


def tab_image(icon, title, size):
    """O ícone; sem ele (não escolhido, ou ausente deste tema), a primeira letra do nome da aba."""
    if icon and Gtk.IconTheme.get_default().has_icon(f"{icon}-symbolic"):
        image = Gtk.Image.new_from_icon_name(f"{icon}-symbolic", Gtk.IconSize.BUTTON)
        image.set_pixel_size(size)
        return image
    label = Gtk.Label(label=title[:1].upper())
    label.get_style_context().add_class("tab-letter")
    return label
