"""Regras puras das abas e das categorias do Launcher: o passo de uma para a outra e quando um botão troca."""
from __future__ import annotations

from input import app_shortcuts
from input.gamepad import normalize_pad_combo
from launcher.rules import mouse_toggle_combo

BTN_TL, BTN_TR = 310, 311               # LB e RB (linux/input-event-codes.h)
BTN_TL2, BTN_TR2 = 312, 313             # LT e RT
TAB_BUTTONS = {BTN_TL: -1, BTN_TR: 1}
CATEGORY_BUTTONS = {BTN_TL2: -1, BTN_TR2: 1}


def step_within(items, current, direction):
    """O vizinho de `current` em `items`, parando nas pontas; se ele não está lá, o primeiro."""
    if current not in items:
        return items[0]
    return items[max(0, min(len(items) - 1, items.index(current) + (1 if direction > 0 else -1)))]


def button_waits_release(config: dict, code: int, home_codes=()) -> bool:
    """O botão faz parte de algum atalho: só troca de aba ou de categoria ao ser solto, se nenhum outro foi apertado com ele."""
    combos = [normalize_pad_combo(config.get("launcher_pad_combo")), mouse_toggle_combo(config),
              *(app.get("shortcut_buttons") for app in config.get("applications") or () if isinstance(app, dict))]
    return any(app_shortcuts.uses_button(combo or (), code, home_codes) for combo in combos)
