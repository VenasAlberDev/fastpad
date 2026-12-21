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


def keyboard_hint(mapping=None, ecodes=None):
    """Botões do controle com função própria no teclado virtual."""
    l = lambda key: _label(mapping, key, ecodes)  # noqa: E731
    return _("{close}: delete · {edit}: space · LB / RB: move the cursor · {start}: done · {back}: cancel").format(
        close=l("close"), edit=l("edit"), start=l("start"), back=l("back"))


def settings_badge(mode, mapping=None, ecodes=None, keyboard_mapping=None):
    """Selo sob a engrenagem: o botão do controle ou a tecla do teclado definidos para Configurações."""
    if mode == GAMEPAD:
        label = _label(mapping, "select", ecodes)
        return "SEL" if label == "SELECT" else label
    return _kl(_kb(keyboard_mapping), "settings")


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
