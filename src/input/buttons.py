"""Nome dos botões do controle. Única tabela: legendas, tela Remapear e desenho do controle usam esta."""
from __future__ import annotations

from i18n import _

# Código evdev -> nome do botão físico. O controle de referência informa X e Y como 307 e 308.
BUTTON_NAMES = {
    304: "A", 305: "B", 307: "X", 308: "Y", 310: "LB", 311: "RB", 312: "LT", 313: "RT",
    314: "SELECT", 315: "START", 316: "HOME", 317: "L3", 318: "R3",
    544: "↑", 545: "↓", 546: "←", 547: "→",
}

# X e Y por driver. O programa todo (nomes, padrões, Remapear, desenho) usa os códigos do controle de referência, o
# 8BitDo pelo `xpad`: 307 é o botão da esquerda (X) e 308 o de cima (Y). Os drivers desta lista seguem o padrão do
# kernel (Documentation/input/gamepad.rst): 307 é o de cima (BTN_NORTH) e 308 o da esquerda (BTN_WEST); a leitura
# troca os dois. Driver fora da lista (`xpad`, `uinput`, desconhecido) fica como chega.
POSITIONAL_DRIVERS = frozenset({"sony", "playstation"})     # DualShock e DualSense: `hid-sony` e `hid-playstation`
_TOP_LEFT_SWAP = {307: 308, 308: 307}


def reference_code(code, driver=""):
    """O código do botão `code`, lido de um controle do `driver`, no controle de referência (a mesma posição)."""
    return _TOP_LEFT_SWAP.get(code, code) if driver in POSITIONAL_DRIVERS else code


def button_label(code, ecodes=None):
    """Nome curto do botão físico para exibir (reflete o remapeamento do usuário)."""
    try:
        code = int(code)
    except (TypeError, ValueError):
        return _("BUTTON")
    if code in BUTTON_NAMES:
        return BUTTON_NAMES[code]
    if ecodes is not None:
        value = getattr(ecodes, "BTN", {}).get(code) or getattr(ecodes, "KEY", {}).get(code)
        if isinstance(value, (tuple, list)):
            value = value[0] if value else None
        if value:
            value = str(value).upper().replace("BTN_", "").replace("KEY_", "")
            return {"SOUTH": "A", "EAST": "B", "NORTH": "Y", "WEST": "X"}.get(value, value.replace("_", " "))
    return _("BUTTON")
