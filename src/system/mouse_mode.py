"""O modo mouse visto de fora do serviço: o Launcher, que pode ser outro processo, mostra o estado e pede a troca.

Dois arquivos na pasta de execução do usuário, cada um com um só autor. O estado, do serviço: existe enquanto ele roda
e traz o controle com o modo ligado (ou suspenso por uma tela), ou nada. O pedido, do Launcher: o controle em que ligar,
ou nada para desligar; o serviço o apaga ao ler.
"""
from __future__ import annotations

import logging
import os
import tempfile

from paths import mouse_request_path, mouse_state_path

LOG = logging.getLogger("fastpad")


def _write(path, text):
    """Troca o arquivo de uma vez: quem lê nunca o vê pela metade."""
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except OSError:
        os.unlink(temporary)
        raise


def publish(device_path):
    """Do serviço: o controle com o modo ligado, ou ""."""
    try:
        _write(mouse_state_path(), device_path)
    except OSError as exc:
        LOG.warning("Could not publish the mouse mode state: %s", exc)


def withdraw():
    """Do serviço, ao sair."""
    mouse_state_path().unlink(missing_ok=True)


def active_device() -> str | None:
    """O controle com o modo ligado, "" se nenhum, ou None se o serviço não está rodando."""
    try:
        return mouse_state_path().read_text(encoding="utf-8")
    except OSError:
        return None


def request(device_path) -> bool:
    """Do Launcher: ligar neste controle quando nenhuma tela estiver aberta, ou desligar (""). False se não deu."""
    try:
        _write(mouse_request_path(), device_path)
    except OSError as exc:
        LOG.warning("Could not ask for the mouse mode: %s", exc)
        return False
    return True


def take_request() -> str | None:
    """Do serviço: o pedido, que só vale uma vez; None se não há."""
    path = mouse_request_path()
    try:
        wanted = path.read_text(encoding="utf-8")
        path.unlink()
    except OSError:
        return None
    return wanted
