"""Atalhos do Cinnamon: uma tabela fixa e as teclas realmente configuradas, lidas (SOMENTE leitura) com `gsettings`."""
from __future__ import annotations

import os
import re
import subprocess

from i18n import _
from system.desktop.shortcuts import parse_accelerator

# Padrões do Cinnamon/Mint; o texto vira "atalho em uso: <descrição>".
STATIC_RESERVED = {
    "alt+tab": _("switch windows"), "alt+shift+tab": _("switch windows (reverse)"),
    "super+tab": _("switch windows"), "alt+f4": _("close the window"), "alt+f2": _("run a command"),
    "alt+space": _("window menu"), "ctrl+alt+t": _("open the terminal"), "ctrl+alt+delete": _("session exit menu"),
    "ctrl+alt+escape": _("restart Cinnamon"), "ctrl+alt+l": _("lock the screen"), "super+l": _("lock the screen"),
    "ctrl+alt+d": _("show the desktop"), "super+d": _("show the desktop"),
    "super+e": _("open the file manager"), "ctrl+alt+up": _("workspace overview"),
    "ctrl+alt+down": _("window overview"), "ctrl+alt+left": _("previous workspace"),
    "ctrl+alt+right": _("next workspace"), "ctrl+alt+shift+left": _("move window to the previous workspace"),
    "ctrl+alt+shift+right": _("move window to the next workspace"), "super+left": _("snap the window to the left"),
    "super+right": _("snap the window to the right"), "super+up": _("maximize the window"),
    "super+down": _("restore the window"), "alt+print": _("screenshot of the window"),
    "shift+print": _("screenshot of an area"), "ctrl+print": _("screenshot to the clipboard"),
    "ctrl+alt+backspace": _("end the graphical session"),
}

_SCHEMAS = ("org.cinnamon.desktop.keybindings", "org.cinnamon.desktop.keybindings.wm",
            "org.cinnamon.desktop.keybindings.media-keys", "org.cinnamon.muffin.keybindings",
            "org.gnome.desktop.wm.keybindings", "org.gnome.settings-daemon.plugins.media-keys")
_CUSTOM = "org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/{}/"


def load_system_bindings(run=subprocess.run):
    """{"ctrl+alt+t": "atalho do sistema (terminal)"} das configurações reais do desktop. Só lê.

    Sem `gsettings`, com erro ou com FASTPAD_NO_GSETTINGS=1 devolve {} (a tabela fixa continua valendo).
    """
    if os.environ.get("FASTPAD_NO_GSETTINGS"):
        return {}
    found = {}

    def call(*args):
        try:
            result = run(["gsettings", *args], capture_output=True, text=True, timeout=2)
        except (OSError, subprocess.SubprocessError, ValueError):
            return ""
        return result.stdout if getattr(result, "returncode", 1) == 0 else ""

    try:
        for schema in _SCHEMAS:
            for line in call("list-recursively", schema).splitlines():
                parts = line.split(None, 2)
                if len(parts) < 3:
                    continue
                for accel in re.findall(r"'([^']*)'", parts[2]):
                    key = parse_accelerator(accel)
                    if key:
                        found.setdefault(key, _("system shortcut ({name})").format(name=parts[1]))
        listing = call("get", "org.cinnamon.desktop.keybindings", "custom-list")
        for name in re.findall(r"'([^']+)'", listing):
            if name == "__dummy__":
                continue
            for accel in re.findall(r"'([^']*)'", call("get", _CUSTOM.format(name), "binding")):
                key = parse_accelerator(accel)
                if key:
                    found.setdefault(key, _("system shortcut (custom {name})").format(name=name))
    except Exception:
        return found
    return found


class CinnamonDesktop:
    name = "cinnamon"

    def __init__(self, read_bindings=load_system_bindings):
        self._read_bindings = read_bindings
        self._shortcuts = None

    def shortcuts(self):
        """{"ctrl+alt+t": descrição}; o `gsettings` é lido uma vez, na primeira consulta."""
        if self._shortcuts is None:
            self._shortcuts = {**STATIC_RESERVED, **self._read_bindings()}
        return self._shortcuts
