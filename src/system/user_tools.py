"""Programas chamados pelo FastPad: o gerenciador de arquivos, o teclado virtual do sistema e os comandos do usuário."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess

VIRTUAL_KEYBOARDS = ("onboard", "florence", "matchbox-keyboard", "wvkbd-mobintl", "squeekboard")


def open_folder(path):
    """Abre a pasta no gerenciador de arquivos, criando-a se faltar. Levanta OSError se não conseguir."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(["xdg-open", str(path)])


def run_command(command):
    """Roda o comando ou script do usuário, sem shell, e espera ele terminar. Levanta OSError ou ValueError se não der
    para iniciar; devolve o código de saída."""
    arguments = [os.path.expanduser(part) for part in shlex.split(command)]
    return subprocess.Popen(arguments, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True, cwd=os.path.expanduser("~")).wait()


def start_virtual_keyboard():
    """Abre o primeiro teclado virtual instalado; devolve (processo, comando), ou None se não houver."""
    for command in VIRTUAL_KEYBOARDS:
        executable = shutil.which(command)
        if not executable:
            continue
        try:
            process = subprocess.Popen(
                [executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            continue
        return process, command
    return None
