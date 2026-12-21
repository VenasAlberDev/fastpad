"""Programas do desktop chamados pelas telas: o gerenciador de arquivos e o teclado virtual do sistema."""
from __future__ import annotations

import shutil
import subprocess

VIRTUAL_KEYBOARDS = ("onboard", "florence", "matchbox-keyboard", "wvkbd-mobintl", "squeekboard")


def open_folder(path):
    """Abre a pasta no gerenciador de arquivos, criando-a se faltar. Levanta OSError se não conseguir."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(["xdg-open", str(path)])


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
