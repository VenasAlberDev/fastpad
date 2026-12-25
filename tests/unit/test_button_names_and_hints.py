"""Um botão tem o mesmo nome em todo lugar, e as legendas são conferidas texto a texto."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from evdev import ecodes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from input import buttons  # noqa: E402
from ui import hints  # noqa: E402

NAMES = {
    304: "A", 305: "B", 307: "X", 308: "Y", 310: "LB", 311: "RB", 312: "LT", 313: "RT",
    314: "SELECT", 315: "START", 316: "HOME", 317: "L3", 318: "R3", 544: "↑", 545: "↓", 546: "←", 547: "→",
}
PAD = {"confirm": 310, "back": 311, "close": 312, "edit": 313, "select": 317, "start": 318, "home": 306}
KEYS = {"confirm": "space", "back": "q", "settings": "F1"}


@pytest.mark.parametrize("code", NAMES)
def test_nome_do_botao_nas_legendas(code):
    assert buttons.button_label(code, ecodes) == NAMES[code]
    assert buttons.button_label(code) == NAMES[code]


def test_nome_de_botao_fora_da_tabela():
    assert [buttons.button_label(code, ecodes) for code in (306, 288, 172, -1, None, "lixo")] == [
        "C", "JOYSTICK", "HOMEPAGE", "BOTÃO", "BOTÃO", "BOTÃO"]
    assert buttons.button_label(306) == "BOTÃO"


def texts(mode, mapping=None, keyboard=None):
    return [function(mode, mapping, ecodes, keyboard) for function in (
        hints.picker_hint, hints.confirm_hint, hints.settings_tooltip,
        hints.confirm_glyph, hints.help_text)]


EXPECTED = {
    "controle": [
        "← / →: escolher · A: abrir · Y: Editar · SELECT: configurações · X: fechar app · B: sair",
        "← / →: alternar entre as opções · A: confirmar · X: não perguntar novamente · B: voltar",
        "Configurações (Select)",
        "X",
        "Use o direcional ou analógico para navegar. Confirmar: A; voltar: B; fechar aplicativo: X; editar iniciador: Y; configurações: SELECT; iniciar: START. O atalho global usa START + SELECT + HOME. Os botões podem ser alterados em Remapear.",
    ],
    "teclado": [
        "← / →: escolher · ENTER ou clique: abrir · Y: Editar · S: configurações · X: fechar app · ESC: sair",
        "← / →: alternar · ENTER: confirmar · X: não perguntar novamente · ESC: voltar",
        "Configurações (S)",
        "X",
        "Use as setas ou Tab para navegar e o mouse para clicar. ENTER ou Espaço: ativar o item selecionado; ESC: salvar e voltar ao Launcher. No Launcher: Y edita, X fecha o aplicativo e S abre as configurações. O atalho global usa START + SELECT + HOME no controle (ou a tecla NitroSense no teclado). As teclas e os botões podem ser alterados em Remapear.",
    ],
    "controle remapeado": [
        "← / →: escolher · LB: abrir · RT: Editar · L3: configurações · LT: fechar app · RB: sair",
        "← / →: alternar entre as opções · LB: confirmar · LT: não perguntar novamente · RB: voltar",
        "Configurações (L3)",
        "LT",
        "Use o direcional ou analógico para navegar. Confirmar: LB; voltar: RB; fechar aplicativo: LT; editar iniciador: RT; configurações: L3; iniciar: R3. O atalho global usa R3 + L3 + C. Os botões podem ser alterados em Remapear.",
    ],
    "teclado remapeado": [
        "← / →: escolher · ESPAÇO ou clique: abrir · Y: Editar · F1: configurações · X: fechar app · Q: sair",
        "← / →: alternar · ESPAÇO: confirmar · X: não perguntar novamente · Q: voltar",
        "Configurações (F1)",
        "X",
        "Use as setas ou Tab para navegar e o mouse para clicar. ESPAÇO ou Espaço: ativar o item selecionado; Q: salvar e voltar ao Launcher. No Launcher: Y edita, X fecha o aplicativo e F1 abre as configurações. O atalho global usa R3 + L3 + C no controle (ou a tecla NitroSense no teclado). As teclas e os botões podem ser alterados em Remapear.",
    ],
}


@pytest.mark.parametrize("name, arguments", [
    ("controle", ("gamepad",)), ("teclado", ("keyboard",)),
    ("controle remapeado", ("gamepad", PAD)), ("teclado remapeado", ("keyboard", PAD, KEYS))])
def test_legendas_texto_a_texto(name, arguments):
    assert texts(*arguments) == EXPECTED[name]


def test_legendas_do_ajuste_de_janelas_dizem_as_teclas_definidas():
    assert hints.windows_hint("window-adjust", "keyboard").startswith("Setas: mover · Shift + Setas: redimensionar")
    keys = {"up": "w", "left": "a", "down": "s", "right": "d"}
    for screen, start in (("window-adjust", "W / S / A / D: mover · Shift + W / S / A / D: "), ("window-actions", "W / S / A / D: ")):
        assert hints.windows_hint(screen, "keyboard", keyboard_mapping=keys).startswith(start)
