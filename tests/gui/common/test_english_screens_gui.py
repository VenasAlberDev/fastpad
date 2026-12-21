"""Beta.12: com o sistema em outro idioma, as telas ficam em inglês; em português, como sempre.

As telas abrem em processos filhos (`support/language_support.py`), um em inglês e outro em português, e cada
texto visível é comparado: em inglês nenhum é um texto do `po/pt_BR.po` nem tem letra acentuada (fora as teclas
de uma letra do teclado virtual, como `ç`); as duas versões
têm os mesmos itens (a tradução não some com nada nem acrescenta).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

import gui_support

gui_support.bootstrap()

import language_support  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import translations  # noqa: E402

PORTUGUESE_ONLY = {pt for en, pt in translations.read_po(ROOT / "po" / "pt_BR.po").items() if pt and pt != en}


@pytest.fixture(scope="module")
def english():
    return language_support.screen_texts("en")


@pytest.fixture(scope="module")
def portuguese():
    return language_support.screen_texts("pt_BR")


def test_em_ingles_nenhum_texto_das_telas_esta_em_portugues(english):
    found = [f"{screen}: {text!r}" for screen, texts in english.items() for text in texts
             if text in PORTUGUESE_ONLY or (len(text) > 1 and any(ord(char) > 127 and char.isalpha() for char in text))]
    assert found == [], "\n".join(found)


def test_em_ingles_os_textos_principais(english):
    assert {"Save", "Cancel", "Remap", "Applications", "Behavior", "Known controllers"} <= set(
        english["config"] + english["iniciador"])
    assert {"YES", "NO"} <= set(english["launcher-confirmar"])


def test_em_portugues_os_textos_de_sempre(portuguese):
    assert {"Salvar", "Cancelar", "Remapear", "Aplicativos", "Comportamento", "Controles conhecidos"} <= set(
        portuguese["config"] + portuguese["iniciador"])
    assert {"SIM", "NÃO"} <= set(portuguese["launcher-confirmar"])


def test_as_duas_versoes_tem_as_mesmas_telas_e_os_mesmos_itens(english, portuguese):
    assert {screen: len(texts) for screen, texts in english.items()} == {
        screen: len(texts) for screen, texts in portuguese.items()}
    assert len(english) == 10
