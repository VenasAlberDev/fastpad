"""Modo de entrada: o usuário está no teclado/mouse ou no controle?

`InputModeTracker` decide a partir dos eventos, ignorando ruído (tremor do ponteiro, analógico em repouso).
Usado pelo Launcher e pelo configurador; os textos de cada modo ficam em `ui/hints.py`.
"""
from __future__ import annotations

import math

GAMEPAD = "gamepad"
KEYBOARD = "keyboard"
MODES = (KEYBOARD, GAMEPAD)

# Deslocamento mínimo (px) do ponteiro para contar como "mouse em uso".
POINTER_MIN_TRAVEL = 3.0
# Zona morta mínima do analógico para contar como "controle em uso".
STICK_INTENT_DEADZONE = 0.25


class InputModeTracker:
    """Estado compartilhado do modo de entrada, com notificação só quando MUDA."""

    def __init__(self, initial=KEYBOARD, on_change=None):
        self.mode = initial if initial in MODES else KEYBOARD
        self.on_change = on_change
        self._pointer_origin = None

    def _set(self, mode):
        if mode == self.mode:
            return False
        self.mode = mode
        if self.on_change is not None:
            self.on_change(mode)
        return True

    def set_mode(self, mode):
        """Define o modo explicitamente (ex.: valor herdado de outro processo)."""
        if mode in MODES:
            self._pointer_origin = None
            return self._set(mode)
        return False

    def note_keyboard(self):
        self._pointer_origin = None
        return self._set(KEYBOARD)

    def note_pointer(self, x, y):
        """Movimento do ponteiro. O primeiro evento só fixa a origem (evita falso positivo
        quando a janela aparece sob um ponteiro parado); depois exige deslocamento real."""
        if self._pointer_origin is None:
            self._pointer_origin = (float(x), float(y))
            return False
        ox, oy = self._pointer_origin
        if math.hypot(float(x) - ox, float(y) - oy) < POINTER_MIN_TRAVEL:
            return False
        self._pointer_origin = (float(x), float(y))
        return self._set(KEYBOARD)

    def note_gamepad(self):
        """Chamar somente para ação INTENCIONAL do controle (ver gamepad_event_is_intentional)."""
        self._pointer_origin = None
        return self._set(GAMEPAD)


def gamepad_event_is_intentional(kind, value, normalized=None, deadzone=STICK_INTENT_DEADZONE):
    """Distingue ação deliberada de ruído.

    kind: "key" (botão), "hat" (direcional digital) ou "axis" (analógico).
    - botão: só o pressionamento (value == 1); soltar não conta;
    - direcional digital: só quando sai do centro;
    - analógico: só acima da zona morta (``normalized`` em -1..1).
    """
    if kind == "key":
        return value == 1
    if kind == "hat":
        return value != 0
    if kind == "axis":
        return normalized is not None and abs(float(normalized)) > deadzone
    return False
