"""Combinações de teclas como texto e o conflito delas com atalhos já usados, em qualquer desktop.

O atalho global do Launcher é lido direto do evdev, sem capturar a tecla: ela continua chegando ao sistema.
Uma combinação já usada (Ctrl+Alt+T, Alt+Tab, Ctrl+C…) dispararia as duas coisas ao mesmo tempo, então a
captura recusa com o motivo. Os atalhos do desktop em uso vêm da integração dele (`desktop.detect()`).

Tudo é comparado como texto "ctrl+alt+t": modificadoras na ordem ctrl, alt, shift, super e a tecla em
minúsculas com o nome do GDK/X11. Não depende de GTK.
"""
from __future__ import annotations

import re

from i18n import _

MODIFIER_ORDER = ("ctrl", "alt", "shift", "super")
_GROUP_OF_CODE = {29: "ctrl", 97: "ctrl", 56: "alt", 100: "alt", 42: "shift", 54: "shift", 125: "super", 126: "super"}

_TOKEN_GROUP = {
    "primary": "ctrl", "control": "ctrl", "ctrl": "ctrl", "ctl": "ctrl",
    "alt": "alt", "mod1": "alt",
    "shift": "shift",
    "super": "super", "mod4": "super", "hyper": "super", "meta": "super",
}

# nome do evdev (sem KEY_) -> nome do X11/GDK em minúsculas
_NAME_ALIASES = {
    "esc": "escape", "enter": "return", "kpenter": "kp_enter", "sysrq": "print", "print": "print",
    "grave": "grave", "leftbrace": "bracketleft", "rightbrace": "bracketright", "pageup": "page_up",
    "pagedown": "page_down", "scrolllock": "scroll_lock", "capslock": "caps_lock", "numlock": "num_lock",
    "backslash": "backslash", "minus": "minus", "equal": "equal", "comma": "comma", "dot": "period",
    "slash": "slash", "semicolon": "semicolon", "apostrophe": "apostrophe", "pause": "pause",
}

# Atalhos que os aplicativos usam em qualquer desktop.
APPLICATION_SHORTCUTS = {}
for _letter, _what in (("c", _("copy")), ("v", _("paste")), ("x", _("cut")), ("z", _("undo")), ("y", _("redo")),
                       ("a", _("select all")), ("s", _("save")), ("w", _("close the tab/window")),
                       ("q", _("quit the application")), ("n", _("new")), ("t", _("new tab")), ("f", _("find")),
                       ("p", _("print")), ("o", _("open"))):
    APPLICATION_SHORTCUTS[f"ctrl+{_letter}"] = _("{action} (common application shortcut)").format(action=_what)


def key_name_from_evdev(code, ecodes=None):
    """Nome da tecla no estilo do X11/GDK (minúsculo) a partir do código evdev; "" se desconhecido."""
    value = getattr(ecodes, "KEY", {}).get(code) if ecodes is not None else None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    if not value:
        return ""
    name = str(value)
    if name.startswith("KEY_"):
        name = name[4:]
    name = name.lower()
    return _NAME_ALIASES.get(name, name)


def combo_text(combo, name_of):
    """"ctrl+alt+t" para a combinação, ou None (sem tecla comum, mais de uma tecla comum ou sem nome)."""
    groups, keys = set(), []
    for code in combo or ():
        group = _GROUP_OF_CODE.get(code)
        if group:
            groups.add(group)
        else:
            keys.append(str(name_of(code) or "").lower())
    if len(keys) != 1 or not keys[0] or not groups:
        return None
    return "+".join([g for g in MODIFIER_ORDER if g in groups] + keys)


def parse_accelerator(text):
    """"<Primary><Alt>t" -> "ctrl+alt+t". None se não for uma combinação (sem modificadora ou tecla de mídia)."""
    match = re.fullmatch(r"((?:<[A-Za-z0-9_]+>)+)([A-Za-z0-9_]+)", str(text or "").strip())
    if not match:
        return None
    groups = set()
    for token in re.findall(r"<([A-Za-z0-9_]+)>", match.group(1)):
        group = _TOKEN_GROUP.get(token.lower())
        if group:
            groups.add(group)
    key = match.group(2).lower()
    if not groups or key.startswith("xf86"):
        return None
    return "+".join([g for g in MODIFIER_ORDER if g in groups] + [key])


def find_conflict(combo, name_of, desktop_shortcuts):
    """Descrição do atalho que `combo` repete, ou None se estiver livre.

    `desktop_shortcuts`: {"ctrl+alt+t": descrição} dos atalhos do desktop em uso.
    """
    text = combo_text(combo, name_of)
    if text is None:
        return None
    what = desktop_shortcuts.get(text) or APPLICATION_SHORTCUTS.get(text)
    return _("This combination is already used by the system: {action}.").format(action=what) if what else None
