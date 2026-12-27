"""Quem entrou por último, guardado pela própria tela de login na pasta dela. Só o nome do usuário.

`original=True`: o que a tela do sistema (`slick-greeter`) guarda, a pessoa selecionada nela. Quando as duas telas se alternam,
a nossa continua com essa pessoa, e lhe conta quem entrou.
"""
from __future__ import annotations

import configparser
import logging
import os
from pathlib import Path

LOG = logging.getLogger("fastpad")
SECTION, KEY = "greeter", "last-user"


def path(original=False) -> Path:
    folder = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return folder / ("slick-greeter/state" if original else "fastpad-login/last-user")


def _state():
    state = configparser.RawConfigParser(strict=False)
    state.optionxform = str
    try:
        state.read(path(original=True), encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError) as exc:
        LOG.warning("Could not understand the state of the original login screen: %s", exc)
        return None
    return state


def read(original=False) -> str:
    if original:
        state = _state()
        return state.get(SECTION, KEY, fallback="").strip() if state else ""
    try:
        return path().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def write(login, original=False):
    if original:
        state = _state()
        if state is None:
            return                      # um formato que não conhecemos fica como está
        if not state.has_section(SECTION):
            state.add_section(SECTION)
        state.set(SECTION, KEY, login)
    target = path(original)
    fresh = target.with_name(f"{target.name}.new")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with fresh.open("w", encoding="utf-8") as handle:
            if original:
                state.write(handle, space_around_delimiters=False)
            else:
                handle.write(login)
        os.replace(fresh, target)
    except OSError as exc:
        LOG.warning("Could not remember who logged in: %s", exc)
