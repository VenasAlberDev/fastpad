"""Teclado das telas de login e bloqueio: páginas, maiúsculas e o que cada tecla devolve."""
from __future__ import annotations

import string

import pytest

from input import password_keys as keys


def press(model, name):
    key = next(key for row in model.rows() for key in row if key.name == name)
    return model.press(key), key.text


def characters(model):
    return {key.text for row in model.rows() for key in row if key.text}


def test_alcanca_todo_caractere_ascii_e_os_acentos_do_portugues():
    found = set()
    for page in keys.PAGES:
        for shift in (keys.OFF, keys.LOCKED):
            model = keys.PasswordKeys()
            model.page, model.shift = page, shift
            found |= characters(model)
    wanted = set(string.ascii_letters + string.digits + string.punctuation + " áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇ")
    assert wanted - found == set()


@pytest.mark.parametrize("page", keys.PAGES)
@pytest.mark.parametrize("shift", (keys.OFF, keys.ONCE, keys.LOCKED))
def test_as_teclas_nao_mudam_de_lugar_entre_as_paginas(page, shift):
    model = keys.PasswordKeys()
    model.page, model.shift = page, shift
    rows = model.rows()
    assert [len(row) for row in rows] == [10, 10, 9, 4]
    typed = [key.text for row in rows for key in row if key.text]
    assert len(typed) == len(set(typed)) and all(len(text) == 1 for text in typed)


def test_maiuscula_vale_uma_letra_e_travada_vale_todas():
    model = keys.PasswordKeys()
    assert press(model, keys.SHIFT) == (None, "")
    assert press(model, "A") == ("type", "A")
    assert press(model, "a") == ("type", "a")
    press(model, keys.SHIFT), press(model, keys.SHIFT)
    assert press(model, "B") == ("type", "B") and press(model, "C") == ("type", "C")
    press(model, keys.SHIFT)
    assert press(model, "d") == ("type", "d")


def test_shift_dos_simbolos_mostra_os_outros_e_nao_se_desfaz_ao_digitar():
    model = keys.PasswordKeys()
    press(model, keys.PAGE_SYMBOLS), press(model, keys.SHIFT)
    assert press(model, "{") == ("type", "{") and press(model, "}") == ("type", "}")
    press(model, keys.SHIFT)
    assert press(model, "1") == ("type", "1")


def test_a_tecla_da_pagina_vai_e_volta():
    model = keys.PasswordKeys()
    press(model, keys.PAGE_ACCENTS)
    assert model.page == keys.ACCENTS
    press(model, keys.PAGE_ACCENTS)
    assert model.page == keys.LETTERS


def test_o_botao_passa_por_simbolos_e_acentos_e_volta_as_letras():
    model, first = keys.PasswordKeys(), []
    for _ in range(4):
        first.append(model.rows()[0][0].text)
        model.next_page()
    assert first == ["q", "1", "á", "q"]


def test_com_a_maiuscula_de_uma_letra_o_botao_vai_aos_simbolos():
    model = keys.PasswordKeys()
    press(model, keys.SHIFT)
    model.next_page()
    assert (model.page, model.shift) == (keys.SYMBOLS, keys.OFF)


def test_apagar_espaco_e_confirmar():
    model = keys.PasswordKeys()
    assert press(model, keys.ERASE)[0] == keys.ERASE
    assert press(model, keys.ENTER)[0] == keys.ENTER
    assert press(model, keys.SPACE) == ("type", " ")


def test_o_modelo_nao_guarda_o_que_foi_digitado():
    model = keys.PasswordKeys()
    before = dict(vars(model))
    for character in "senha":
        press(model, character)
    assert vars(model) == before
