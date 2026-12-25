"""Regras puras: o que distingue os processos de um aplicativo dos de outro, pelo comando configurado."""
from __future__ import annotations

import re
import shlex
from functools import lru_cache
from pathlib import PurePath

from launcher.rules import build_launch_argv

# Executáveis que só rodam o programa de verdade (passado como argumento): o nome deles não identifica
# o app. `python3 jogo.py` casando só por "python3" pegava todo processo Python do usuário, inclusive o
# monitor (code review da 1.0.0-beta.1).
_INTERPRETER_NAME = re.compile(
    r"(?:python|pypy|perl|ruby|lua|php)[\d.]*|sh|bash|dash|zsh|ksh|mksh|fish|node|nodejs|java|"
    r"wine|wine64|mono|luajit")


def without_env(tokens):
    """O comando depois de `env [opções] [VAR=x...]`; os mesmos tokens se não houver `env` ou nada depois dele."""
    if not tokens or PurePath(tokens[0]).name != "env":
        return tokens
    rest = tokens[1:]
    while rest and (rest[0].startswith("-") or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", rest[0], re.DOTALL)):
        rest = rest[1:]
    return rest or tokens


def flatpak_app_id(tokens):
    """Identificador num `flatpak run [opções] <id>`, "" se faltar, ou None se o comando não é esse."""
    if PurePath(tokens[0]).name != "flatpak" or "run" not in tokens:
        return None
    # O comando que vem do menu do sistema tem opções antes do identificador (--branch=stable, --command=...).
    return next((token for token in tokens[tokens.index("run") + 1:] if not token.startswith("-")), "")


def application_identity(app):
    """O que distingue os processos do aplicativo dos de outro; None se não dá para saber.

    Dois aplicativos com a mesma identidade são indistinguíveis em execução (LibreOffice Writer e Calc)."""
    app = app or {}
    return _identity_of(str(app.get("command", "")), str(app.get("arguments", "")))


@lru_cache(maxsize=2048)
def _identity_of(command, arguments):
    """Guardada: "Todos os aplicativos" a pede do menu rápido inteiro, para cada linha, a cada passo (22 ms com 30)."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    if not tokens:
        return None
    app_id = flatpak_app_id(tokens)
    return ("flatpak", app_id) if app_id is not None else process_identity({"command": command, "arguments": arguments})


def process_identity(app):
    """(nome do executável, script) que identificam os processos do app configurado.

    script é None para um executável próprio (casa só pelo nome), o primeiro argumento que não é
    opção para um interpretador, ou "" quando o interpretador não recebe nenhum. `env VAR=x cmd`
    vale como `cmd`.
    """
    app = app or {}
    try:
        tokens = build_launch_argv(app.get("command", ""), app.get("arguments", ""))
    except ValueError:
        return None
    tokens = without_env(tokens)
    target = PurePath(tokens[0]).name.casefold()
    if not target:
        return None
    if not _INTERPRETER_NAME.fullmatch(target):
        return target, None
    script = next((token for token in tokens[1:] if token and not token.startswith("-")), "")
    return target, script
