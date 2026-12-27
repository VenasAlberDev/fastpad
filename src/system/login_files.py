"""O fundo, a foto e o volume dos sons da tela de login: a pasta da pessoa é fechada para ela, então o serviço os copia para uma aberta.

`resources/setup/setup.sh` cria `/var/lib/fastpad-login/<usuário>`, de cada pessoa. A tela de login só aceita dali um arquivo
comum da própria pessoa: um atalho ou um cano no lugar dele a prenderia ou mostraria o arquivo de outro.
"""
from __future__ import annotations

import getpass
import logging
import os
import pwd
import stat
from pathlib import Path

LOG = logging.getLogger("fastpad")
FOLDER = "var/lib/fastpad-login"
BACKGROUND, FACE, VOLUME = "background", "face", "volume"
LARGEST = 40 * 1024 * 1024


def folder(login) -> Path:
    return Path(os.environ.get("FASTPAD_SYSTEM_ROOT") or "/") / FOLDER / login


def _read(path, owner=None):
    """O conteúdo de um arquivo comum, ou None. `owner`: só se for desse usuário, e sem seguir atalho."""
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | (os.O_NOFOLLOW if owner is not None else 0)
    try:
        with open(os.open(path, flags), "rb") as handle:
            found = os.fstat(handle.fileno())
            if not stat.S_ISREG(found.st_mode) or found.st_size > LARGEST or owner not in (None, found.st_uid):
                LOG.warning("Picture ignored: %s", path)
                return None
            return handle.read(LARGEST)
    except OSError as exc:
        LOG.debug("No picture at %s: %s", path, exc)
        return None


def read_picture(path):
    """Uma imagem da própria pessoa, de onde ela a guarda."""
    return _read(path) if path else None


def published(login, name):
    """O que a pessoa publicou para a tela de login, ou None."""
    try:
        owner = pwd.getpwnam(login).pw_uid
    except (KeyError, ValueError):
        return None
    return _read(folder(login) / name, owner)


def sound_settings(login):
    """As opções de som da pessoa, para o `PLAYER`. Vazio, que é o padrão do programa, se ela não as publicou."""
    try:
        volume = int(published(login, VOLUME) or b"")
    except ValueError:
        return {}
    return {"sounds_enabled": volume > 0, "sounds_volume": volume}


def signature(background, volume):
    """Muda quando há o que publicar de novo: os arquivos de origem ou a pasta."""
    def moment(path):
        try:
            found = os.stat(path)
            return found.st_mtime_ns, found.st_size
        except OSError:
            return None
    place = folder(getpass.getuser())
    return background, volume, moment(background) if background else None, moment(Path.home() / ".face"), place.is_dir()


def publish(background, volume):
    """Copia o fundo escolhido, a `~/.face` e o volume dos sons (0: desligados); retira o que a pessoa deixou de usar. Sem a pasta (tela de login não
    instalada), nada."""
    place = folder(getpass.getuser())
    if not place.is_dir():
        return
    for name, content in ((BACKGROUND, read_picture(background)), (FACE, read_picture(Path.home() / ".face")),
                          (VOLUME, str(volume).encode())):
        target = place / name
        try:
            if content is None:
                # Um fundo escolhido que não se lê agora (disco desconectado) continua valendo na tela de login.
                if name == FACE or not background:
                    target.unlink(missing_ok=True)
            elif read_picture(target) != content:
                fresh = place / f".{name}.new"
                fresh.write_bytes(content)
                fresh.chmod(0o644)
                os.replace(fresh, target)
        except OSError as exc:
            LOG.warning("Could not publish the %s for the login screen: %s", name, exc)
