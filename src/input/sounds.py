"""Sons da interface, regras puras: os eventos, o volume e o que tocar ao passar de uma tela a outra.

Cada evento tem um arquivo em `resources/sounds/` (`tools/build-sounds.py` os gera)."""
from __future__ import annotations

import math

EVENTS = (
    "navigate_up", "navigate_down", "navigate_side", "tab", "scroll", "click", "select", "back",
    "switch_on", "switch_off", "check_on", "check_off", "window_open", "window_close",
    "app_open", "app_close", "launcher_open", "launcher_close", "error",
    "item_up", "item_down", "item_side", "mouse_on", "mouse_off", "press",
    "erase", "reveal_on", "reveal_off", "page", "shift_on", "shift_lock", "shift_off",       # teclado do login e do bloqueio
)

# O volume tem um switch próprio para desligar: a barra não chega ao silêncio.
VOLUME_MIN, VOLUME_MAX, DEFAULT_VOLUME = 10, 100, 85

# Repetidos depressa: atrasado, o som já não corresponde ao que está na tela, e é melhor não tocar.
DROPPABLE = frozenset({"navigate_up", "navigate_down", "navigate_side", "item_up", "item_down", "item_side", "scroll"})
LATE_SECONDS = 0.08
SCROLL_PIXELS = 120             # quanto a página anda entre um som de rolagem e o seguinte
SCROLL_SECONDS = 0.05           # e o tempo mínimo entre eles: mais depressa soa mais vezes, até o som virar um zumbido
CLOSINGS = ("window_close", "launcher_close")      # as Configurações soam como o Launcher
DOUBLED_SECONDS = 0.1          # janelas que fecham juntas (pelo atalho global) soam uma vez só


def normalize_volume(value) -> int:
    try:
        return max(VOLUME_MIN, min(VOLUME_MAX, int(value)))
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_VOLUME


def volume_db(percent) -> int:
    """Ganho do volume escolhido, na curva cúbica dos controles de volume do sistema.

    Em dB inteiros: a libcanberra lê o número no idioma do sistema e, em português, recusa "-13.3" e não toca."""
    return round(60 * math.log10(normalize_volume(percent) / 100))


def too_late(event, waited) -> bool:
    """O som esperou demais na fila? Abrir, fechar e erro tocam sempre."""
    return event in DROPPABLE and waited > LATE_SECONDS


def doubled(event, previous, elapsed) -> bool:
    """É o fechamento de outra janela logo depois do de uma?"""
    return event in CLOSINGS and previous in CLOSINGS and elapsed < DOUBLED_SECONDS


def navigation_event(direction, to_app=False) -> str:
    """O som de andar; `to_app`: a seleção chegou a um aplicativo do Launcher, que soa diferente dos outros itens."""
    return ("navigate_" if to_app else "item_") + (direction if direction in ("up", "down") else "side")


def launcher_event(opening, other="") -> str | None:
    """O som do Launcher ao abrir ou fechar; `other` é o que entra ou sai no lugar dele ("app", "settings" ou "mouse").

    Uma transição tem um som só, o da outra tela: abrir um aplicativo, ir às Configurações ou voltar delas; e o do modo
    mouse, quando o botão dele fecha o Launcher."""
    if other in ("app", "settings", "mouse"):
        return None
    return "launcher_open" if opening else "launcher_close"
