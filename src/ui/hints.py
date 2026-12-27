"""Legendas que dependem do modo de entrada (teclado/mouse ou controle), para o Launcher e o configurador.

Refletem as teclas e os botões definidos pelo usuário. Só aparece o que realmente faz a ação naquele modo; uma
ação que só existe no controle não ganha um atalho de teclado inventado. Sem GTK.
"""
from __future__ import annotations

from i18n import _
from input import keyboard
from input.buttons import button_label
from input.mode import GAMEPAD


def _mapping(mapping):
    base = {"confirm": 304, "back": 305, "close": 307, "edit": 308, "select": 314,
            "start": 315, "home": 316}
    base.update(mapping or {})
    return base


def _label(mapping, key, ecodes):
    return button_label(_mapping(mapping)[key], ecodes)


# ---------------------------------------------------------------- legendas
def _kb(keyboard_mapping):
    return keyboard.normalize_keyboard_mapping(keyboard_mapping)


def _kl(kb, action):
    return keyboard.key_label(kb[action])


def picker_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda abaixo dos aplicativos (tela principal do Launcher).

    Reflete as teclas/botões DEFINIDOS: remapeamento do controle (por controle) e do teclado."""
    if mode == GAMEPAD:
        l = lambda key: _label(mapping, key, ecodes)  # noqa: E731
        return _("← / →: choose · {confirm}: open · {edit}: Edit · {settings}: settings · {close}: close app · "
                 "{back}: exit").format(confirm=l("confirm"), edit=l("edit"), settings=l("select"),
                                         close=l("close"), back=l("back"))
    kb = _kb(keyboard_mapping)
    return _("{left} / {right}: choose · {confirm} or click: open · {edit}: Edit · {settings}: settings · "
             "{close}: close app · {back}: exit").format(
        left=_kl(kb, "left"), right=_kl(kb, "right"), confirm=_kl(kb, "confirm"), edit=_kl(kb, "edit"),
        settings=_kl(kb, "settings"), close=_kl(kb, "close"), back=_kl(kb, "back"))


def tab_keys(mode):
    """O que passa para a aba anterior e para a próxima."""
    if mode == GAMEPAD:
        return "LB", "RB"
    return keyboard.key_label("Prior"), keyboard.key_label("Next")


def category_keys(mode):
    """O que passa para a categoria anterior e para a próxima."""
    if mode == GAMEPAD:
        return "LT", "RT"
    return keyboard.key_label("Home"), keyboard.key_label("End")


def edit_label(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """O botão ou a tecla de Editar (Y), para os avisos que pedem que ele seja apertado."""
    return _label(mapping, "edit", ecodes) if mode == GAMEPAD else _kl(_kb(keyboard_mapping), "edit")


def programs_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda da tela com todos os aplicativos."""
    if mode == GAMEPAD:
        l = lambda key: _label(mapping, key, ecodes)  # noqa: E731
        return _("← / →: category · ↑ / ↓: application · {confirm}: open · {edit}: add to or remove from the quick menu · "
                 "{back}: back").format(confirm=l("confirm"), edit=l("edit"), back=l("back"))
    kb = _kb(keyboard_mapping)
    return _("{left} / {right}: category · {up} / {down}: application · {confirm} or click: open · "
             "{edit}: add to or remove from the quick menu · {back}: back").format(
        left=_kl(kb, "left"), right=_kl(kb, "right"), up=_kl(kb, "up"), down=_kl(kb, "down"),
        confirm=_kl(kb, "confirm"), edit=_kl(kb, "edit"), back=_kl(kb, "back"))


def category_choice_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda da pergunta "em qual categoria?"."""
    if mode == GAMEPAD:
        return _("← / →: choose · {confirm}: add · {back}: back").format(
            confirm=_label(mapping, "confirm", ecodes), back=_label(mapping, "back", ecodes))
    kb = _kb(keyboard_mapping)
    return _("{left} / {right}: choose · {confirm} or click: add · {back}: back").format(
        left=_kl(kb, "left"), right=_kl(kb, "right"), confirm=_kl(kb, "confirm"), back=_kl(kb, "back"))


def confirm_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda da confirmação (SIM/NÃO)."""
    if mode == GAMEPAD:
        l = lambda key: _label(mapping, key, ecodes)  # noqa: E731
        return _("← / →: switch between the options · {confirm}: confirm · {close}: don't ask again · "
                 "{back}: back").format(confirm=l("confirm"), close=l("close"), back=l("back"))
    kb = _kb(keyboard_mapping)
    return _("{left} / {right}: switch · {confirm}: confirm · {close}: don't ask again · {back}: back").format(
        left=_kl(kb, "left"), right=_kl(kb, "right"), confirm=_kl(kb, "confirm"), close=_kl(kb, "close"),
        back=_kl(kb, "back"))


def power_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda do menu de energia e da pergunta dele."""
    if mode == GAMEPAD:
        return _("← / →: choose · {confirm}: confirm · {back}: back").format(
            confirm=_label(mapping, "confirm", ecodes), back=_label(mapping, "back", ecodes))
    kb = _kb(keyboard_mapping)
    return _("{left} / {right}: choose · {confirm} or click: confirm · {back}: back").format(
        left=_kl(kb, "left"), right=_kl(kb, "right"), confirm=_kl(kb, "confirm"), back=_kl(kb, "back"))


def usage_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None, listing=False, detailed=False, next_order="memory"):
    """Linha de ajuda do uso do sistema. `listing`: com a lista de programas aberta; `next_order`: a ordem a que Y passa."""
    if listing:
        text = {"percent": _("↑ / ↓: choose · {close}: close program · {edit}: sort by CPU · {back}: close the list"),
                "gpu": _("↑ / ↓: choose · {close}: close program · {edit}: sort by GPU · {back}: close the list"),
                "memory": _("↑ / ↓: choose · {close}: close program · {edit}: sort by RAM · {back}: close the list")}[next_order]
    else:
        text = (_("{close}: open programs · {edit}: fewer details · {back}: back") if detailed else
                _("{close}: open programs · {edit}: more details · {back}: back"))
    kb = _kb(keyboard_mapping)
    return text.format(**{key: _label(mapping, key, ecodes) if mode == GAMEPAD else _kl(kb, key)
                          for key in ("close", "edit", "back")})


def levels_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda da aba Tela e som."""
    if mode == GAMEPAD:
        return _("Bars: ↑ / ↓ · Options: ← / → · {confirm}: mute or apply · {back}: back").format(
            confirm=_label(mapping, "confirm", ecodes), back=_label(mapping, "back", ecodes))
    kb = _kb(keyboard_mapping)
    return _("Bars: {up} / {down} · Options: {left} / {right} · {confirm}: mute or apply · {back}: back").format(
        **{key: _kl(kb, key) for key in ("up", "down", "left", "right", "confirm", "back")})


def question_hint(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda de uma pergunta de duas respostas."""
    if mode == GAMEPAD:
        return _("← / →: choose · {confirm}: confirm · {back}: back").format(
            confirm=_label(mapping, "confirm", ecodes), back=_label(mapping, "back", ecodes))
    kb = _kb(keyboard_mapping)
    return _("{left} / {right}: choose · {confirm}: confirm · {back}: back").format(
        **{key: _kl(kb, key) for key in ("left", "right", "confirm", "back")})


def button_name(action, mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """O botão ou a tecla de uma ação, como as legendas o chamam."""
    return _label(mapping, action, ecodes) if mode == GAMEPAD else _kl(_kb(keyboard_mapping), action)


def confirm_name(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    return button_name("confirm", mode, mapping, ecodes, keyboard_mapping)


def _directions(kb):
    """As teclas de direção: "Setas" enquanto forem elas, porque os quatro nomes não cabem na faixa do ajuste."""
    names = ("up", "down", "left", "right")
    if all(kb[name] == keyboard.DEFAULT_KEYBOARD_MAPPING[name] for name in names):
        return _("Arrows")
    return " / ".join(_kl(kb, name) for name in names)


def windows_hint(screen, mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Linha de ajuda das telas de janelas (`launcher/window_rules.py`, `MODES`)."""
    if mode == GAMEPAD:
        text = {
            "windows": _("↑ / ↓: choose · {confirm}: go to it · {close}: close it · {edit}: position and size · "
                         "{back}: back"),
            "window-actions": _("Arrows: choose · {confirm}: apply · {back}: back"),
            "window-adjust": _("Left stick or D-pad: move · right stick: resize · {confirm}: keep · {back}: undo"),
        }[screen]
        return text.format(**{key: _label(mapping, key, ecodes) for key in ("confirm", "close", "edit", "back")})
    kb = _kb(keyboard_mapping)
    text = {
        "windows": _("{up} / {down}: choose · {confirm} or click: go to it · {close}: close it · "
                     "{edit}: position and size · {back}: back"),
        "window-actions": _("{directions}: choose · {confirm} or click: apply · {back}: back"),
        "window-adjust": _("{directions}: move · Shift + {directions}: resize · {confirm}: keep · {back}: undo"),
    }[screen]
    return text.format(directions=_directions(kb),
                       **{key: _kl(kb, key) for key in ("up", "down", "confirm", "close", "edit", "back")})


def keyboard_hint(mapping=None, ecodes=None):
    """Botões do controle com função própria no teclado virtual."""
    l = lambda key: _label(mapping, key, ecodes)  # noqa: E731
    return _("{close}: delete · {edit}: space · LB / RB: move the cursor · {start}: done · {back}: cancel").format(
        close=l("close"), edit=l("edit"), start=l("start"), back=l("back"))


def settings_tooltip(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    if mode == GAMEPAD:
        return _("Settings ({key})").format(key=_label(mapping, "select", ecodes).title())
    return _("Settings ({key})").format(key=_kl(_kb(keyboard_mapping), "settings"))


def confirm_glyph(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Tecla/botão que alterna 'Não perguntar novamente'."""
    if mode == GAMEPAD:
        return _label(mapping, "close", ecodes)
    return _kl(_kb(keyboard_mapping), "close")


def help_text(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Texto do diálogo Ajuda do configurador."""
    l = lambda key: _label(mapping, key, ecodes)  # noqa: E731
    if mode == GAMEPAD:
        return _(
            "Use the D-pad or the analog stick to navigate. Confirm: {confirm}; back: {back}; "
            "close application: {close}; edit launcher entry: {edit}; settings: {select}; launch: {start}. "
            "The global shortcut uses {start} + {select} + {home}. The buttons can be changed in Remap."
        ).format(confirm=l("confirm"), back=l("back"), close=l("close"), edit=l("edit"), select=l("select"),
                 start=l("start"), home=l("home"))
    kb = _kb(keyboard_mapping)
    return _(
        "Use the arrow keys or Tab to navigate and the mouse to click. {confirm} or Space: activate the selected "
        "item; {back}: save and return to the Launcher. In the Launcher: {edit} edits, {close} closes the "
        "application and {settings} opens the settings. The global shortcut uses {start} + {select} + {home} on the "
        "controller (or the NitroSense key on the keyboard). The keys and the buttons can be changed in Remap."
    ).format(confirm=_kl(kb, "confirm"), back=_kl(kb, "back"), edit=_kl(kb, "edit"), close=_kl(kb, "close"),
             settings=_kl(kb, "settings"), start=l("start"), select=l("select"), home=l("home"))
