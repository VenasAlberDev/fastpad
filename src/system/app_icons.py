"""Acha o ícone de um aplicativo configurado entre os programas instalados (.desktop).

Comum aos cartões do Launcher e à prévia do configurador. A leitura dos programas vem de fora (é do Gio) e
acontece uma vez por `AppIconFinder`: crie um por janela, ou chame `clear()` para ver programas novos.
"""
from __future__ import annotations

import logging
import shlex
from pathlib import Path

from launcher.process_identity import without_env

LOG = logging.getLogger("fastpad")


def _token(value):
    return "".join(ch for ch in str(value or "").lower() if ch.isalnum())


def _executable_name(command):
    """Nome do executável de uma linha de comando, em minúsculas; `env VAR=x programa` vale como `programa`."""
    command = str(command or "")
    try:
        command = without_env(shlex.split(command))[0]
    except (ValueError, IndexError):
        pass
    return Path(command).name.lower()


class AppIconFinder:
    """`read_programs()` devolve (nome, executável, ícone ou None, *identificadores) de cada programa instalado."""

    def __init__(self, read_programs):
        self._read_programs = read_programs
        self.clear()

    def clear(self):
        self._programs = None
        self._found = {}

    def find(self, name, command):
        """(ícone do programa ou None, nomes a procurar no tema, do mais ao menos provável)."""
        key = (str(name or "").strip(), str(command or "").strip())
        if key not in self._found:
            self._found[key] = self._search(*key)
        return self._found[key]

    def name_of(self, *candidates):
        """O nome do programa instalado que cada candidato, na ordem, identifica: pelos identificadores, pelo nome ou pelo executável.

        O executável só vale se for de um programa só: os do LibreOffice têm todos o mesmo."""
        for wanted in filter(None, map(_token, candidates)):
            for matches in (lambda program: wanted in program[4], lambda program: program[0] == wanted,
                            lambda program: _token(program[1]) == wanted):
                names = {program[3] for program in self._installed() if matches(program)}
                if len(names) == 1:
                    return names.pop()
        return None

    def _installed(self):
        if self._programs is None:
            self._programs = []
            try:
                for name, executable, icon, *identifiers in self._read_programs():
                    self._programs.append((_token(name), _executable_name(executable), icon, str(name),
                                           {_token(each) for each in identifiers} - {""}))
            except Exception:
                LOG.debug("Failed to read the .desktop metadata", exc_info=True)
        return self._programs

    def _search(self, name, command):
        executable, name_token = _executable_name(command), _token(name)
        best_score, best_icon = 0, None
        for program_token, program_executable, icon, _name, _identifiers in self._installed():
            score = 0
            if executable and program_executable == executable:
                score += 100
            if name_token and program_token == name_token:
                score += 80
            elif name_token and (name_token in program_token or program_token in name_token):
                score += 35
            if icon is not None and score > best_score:       # no empate vale o primeiro
                best_score, best_icon = score, icon
        names = []
        if hasattr(best_icon, "get_names"):
            try:
                names.extend(best_icon.get_names())
            except Exception:
                pass
        # Nomes convencionais também, para quando os metadados são pobres.
        for token in (executable, name.lower(), name.lower().replace(" ", "-")):
            if token and token not in names:
                names.append(token)
        return best_icon, tuple(names)
