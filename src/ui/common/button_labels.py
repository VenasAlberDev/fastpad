"""Nomes das funções do controle e dos botões, como aparecem nas telas."""
from __future__ import annotations

from i18n import _
from input.buttons import button_label
from input.gamepad import normalize_pad_combo

try:
    from evdev import ecodes
except Exception:
    ecodes = None

BUTTON_FUNCTIONS = [
    ("confirm", _("Confirm")), ("back", _("Back")),
    ("close", _("Close application")), ("edit", _("Edit launcher entry")),
    ("select", _("Settings")), ("start", _("Launch")),
    ("home", _("Global shortcut (opens the Launcher)")),
    ("dpad_up", _("D-pad up")), ("dpad_down", _("D-pad down")),
    ("dpad_left", _("D-pad left")), ("dpad_right", _("D-pad right")),
]


def pad_shortcut_text(mapping, combo=None):
    """Atalho global do controle: a combinação livre (0.12.0) ou, sem ela, HOME + SELECT + START
    (com os botões atribuídos no momento)."""
    free = normalize_pad_combo(combo)
    if free:
        return " + ".join(friendly_button_label(code) for code in free)
    return " + ".join(friendly_button_label((mapping or {}).get(item)) for item in ("home", "select", "start"))


def friendly_button_label(code):
    """Return a compact, human-readable label without exposing evdev numbers."""
    return button_label(code, ecodes)
