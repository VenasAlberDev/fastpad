"""O que a tela de login sabe de cada usuário e de cada sessão. Fora de `lightdm.py`, que só carrega onde há LightDM."""
from __future__ import annotations

from typing import NamedTuple


class User(NamedTuple):
    login: str
    name: str
    picture: str
    session: str


class Session(NamedTuple):
    key: str
    name: str
