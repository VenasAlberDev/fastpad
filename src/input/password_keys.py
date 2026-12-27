"""Teclas do teclado das telas de login e bloqueio, e o que cada botão do controle faz nele: regras puras, sem GTK.

Um caractere digitado sai do `press` e não fica guardado aqui: quem recebe é a tela.
"""
from __future__ import annotations

from typing import NamedTuple

LETTERS, SYMBOLS, ACCENTS = "letters", "symbols", "accents"
SHIFT, ERASE, PAGE_SYMBOLS, PAGE_ACCENTS, SPACE, ENTER = "shift", "erase", "symbols", "accents", "space", "enter"
OFF, ONCE, LOCKED = range(3)
SHIFT_SOUNDS = {OFF: "shift_off", ONCE: "shift_on", LOCKED: "shift_lock"}

# As três primeiras linhas de cada página têm 10, 10 e 7 teclas: trocar de página não tira a tecla em foco do lugar.
ROWS = {
    LETTERS: ("qwertyuiop", "asdfghjklç", "zxcvbnm"),
    SYMBOLS: ("1234567890", "@#$%&*()-_", ".,?!'\"/"),
    ACCENTS: ("áàâãäéèêëí", "ìîïóòôõöúù", "ûüñýÿåæ"),
}
MORE_SYMBOLS = ("+=<>[]{}|\\", "~`^:;€£¢°§", "ºª´¨¬²³")      # SYMBOLS com o Shift
PAGES = (LETTERS, SYMBOLS, ACCENTS)

# Botão, pela posição no controle -> ação. O desenho de cada um: resources/icons/buttons/<família>/<posição>.svg
BUTTONS = {"dpad": "move", "left_shoulder": "shift", "south": "select", "east": "erase", "north": "reveal",
           "right_shoulder": "page", "start": "enter"}


class Key(NamedTuple):
    name: str           # a função, ou o próprio caractere
    text: str = ""      # o que ela digita; vazio nas de função


class PasswordKeys:
    def __init__(self):
        self.page, self.shift = LETTERS, OFF

    def rows(self) -> list[list[Key]]:
        characters = MORE_SYMBOLS if self.page == SYMBOLS and self.shift else ROWS[self.page]
        if self.shift and self.page != SYMBOLS:
            characters = [row.upper() for row in characters]
        first, second, third = ([Key(character, character) for character in row] for row in characters)
        return [first, second, [Key(SHIFT), *third, Key(ERASE)],
                [Key(PAGE_SYMBOLS), Key(PAGE_ACCENTS), Key(SPACE, " "), Key(ENTER)]]

    def press(self, key: Key) -> str | None:
        """Muda a página ou as maiúsculas, se for o caso; devolve a ação para a tela: "type", ERASE, ENTER ou None."""
        if key.name == SHIFT:
            self.shift = (self.shift + 1) % 3 if self.page != SYMBOLS else (OFF if self.shift else LOCKED)
        elif key.name in (PAGE_SYMBOLS, PAGE_ACCENTS):
            self.show(LETTERS if self.page == key.name else key.name)
        elif key.name in (ERASE, ENTER):
            return key.name
        else:
            if self.shift == ONCE:
                self.shift = OFF
            return "type"
        return None

    def sound(self, key: Key) -> str:
        """O som (`input/sounds.py`) da tecla que acabou de passar por `press`: o do Shift diz como ele ficou."""
        if key.name == SHIFT:
            return SHIFT_SOUNDS[self.shift]
        if key.name in (PAGE_SYMBOLS, PAGE_ACCENTS):
            return "page"
        return "erase" if key.name == ERASE else "click"

    def next_page(self):
        """O botão que troca o teclado: letras, símbolos, acentos. As maiúsculas são do botão do Shift."""
        self.show(PAGES[(PAGES.index(self.page) + 1) % len(PAGES)])

    def show(self, page):
        self.page, self.shift = page, OFF
