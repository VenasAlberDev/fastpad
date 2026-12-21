"""Atalho próprio de cada aplicativo: formato, qual disparou e quais se confundem. Regras puras.

Cada aplicativo guarda `shortcut_keys` (uma a quatro teclas) e `shortcut_buttons` (dois a quatro botões),
em códigos evdev; vazio = sem atalho. Ctrl, Alt, Shift e Super precisam ser exatamente os do atalho: F9 e
Ctrl+F9 são dois atalhos.
"""
from __future__ import annotations

from input.gamepad import normalize_pad_combo, pad_combo_pressed
from input.keyboard import (
    MAX_COMBO_KEYS, MODIFIER_GROUPS, NITRO_ALIAS_CODES, combo_main_key, normalize_combo,
)

_SAME_KEY = {codes[1]: codes[0] for _group, codes in MODIFIER_GROUPS}       # direita vale pela esquerda
_SAME_KEY[NITRO_ALIAS_CODES[1]] = NITRO_ALIAS_CODES[0]
_MODIFIERS = frozenset(codes[0] for _group, codes in MODIFIER_GROUPS)


def normalize_keys(value) -> list:
    """Códigos válidos e sem repetição, com ao menos uma tecla comum; senão []."""
    codes = normalize_combo(value)
    return codes if combo_main_key(codes) is not None and len(codes) <= MAX_COMBO_KEYS else []


def _split(codes) -> tuple:
    """(modificadoras, teclas comuns), com as teclas equivalentes reduzidas a uma só."""
    keys = {_SAME_KEY.get(code, code) for code in codes or ()}
    return keys & _MODIFIERS, keys - _MODIFIERS


def app_for_keys(apps, pressed, code):
    """Posição do aplicativo cujo atalho a tecla `code`, recém-apertada, completou; None se nenhum."""
    modifiers, ordinary = _split(pressed)
    code = _SAME_KEY.get(code, code)
    for index, app in enumerate(apps or ()):
        wanted_modifiers, wanted = _split(app.get("shortcut_keys"))
        if wanted and wanted <= ordinary and modifiers == wanted_modifiers and code in wanted | modifiers:
            return index
    return None


def app_for_buttons(apps, pressed, code, home_codes=()):
    """Posição do aplicativo cujo atalho o botão `code`, recém-apertado, completou; None se nenhum."""
    homes = set(home_codes)
    for index, app in enumerate(apps or ()):
        combo = app.get("shortcut_buttons") or []
        if uses_button(combo, code, homes) and pad_combo_pressed(combo, pressed, homes):
            return index
    return None


def uses_button(combo, code, home_codes=()) -> bool:
    return code in combo or (code in home_codes and bool(set(home_codes) & set(combo)))


def keys_clash(one, other) -> bool:
    """Os dois atalhos são iguais ou um dispararia enquanto o outro é apertado (F1 e F1+F2)?"""
    modifiers, keys = _split(one)
    other_modifiers, other_keys = _split(other)
    return bool(keys and other_keys) and modifiers == other_modifiers and (
        keys <= other_keys or other_keys <= keys)


def clashes_with_global(keys, global_keys) -> bool:
    """Como `keys_clash`, mas o atalho global dispara também com modificadoras a mais."""
    modifiers, ordinary = _split(keys)
    global_modifiers, global_ordinary = _split(global_keys)
    return keys_clash(keys, global_keys) or (
        bool(global_ordinary) and global_ordinary < ordinary and global_modifiers <= modifiers)


def buttons_clash(one, other, home_codes=()) -> bool:
    """Um conjunto de botões contém o outro? Os apelidos do HOME contam como um botão só."""
    homes = set(home_codes)
    first, second = ({"home" if code in homes else code for code in combo or ()} for combo in (one, other))
    return bool(first and second) and (first <= second or second <= first)


normalize_buttons = normalize_pad_combo
