"""Avisa o processo que tem uma tela do Launcher aberta de que o atalho global foi apertado, ou de que ela foi pedida de novo
pelo menu do sistema.

Só o monitor enxerga o atalho, mas a tela aberta pode ser de outro processo (configurações, editor de um
iniciador, `--open-launcher`). Quem abre a tela já segura um `flock`; depois de instalar o tratador de
`TOGGLE_SIGNAL` e `RAISE_SIGNAL`, grava o próprio pid nesse arquivo. O monitor só manda o sinal se o lock está em uso e
se o processo trata o sinal: sem tratador, ele seria encerrado.
"""
from __future__ import annotations

import fcntl
import os
import signal
from pathlib import Path

TOGGLE_SIGNAL = signal.SIGUSR1        # volta ao foco ou, já em foco, fecha
RAISE_SIGNAL = signal.SIGUSR2         # só volta ao foco


def announce(descriptor: int) -> None:
    """Grava o pid no lock que este processo segura. Só depois de instalar o tratador do sinal."""
    withdraw(descriptor)
    os.pwrite(descriptor, str(os.getpid()).encode("ascii"), 0)


def withdraw(descriptor: int) -> None:
    """Apaga o pid deixado no lock por quem o segurou antes."""
    os.ftruncate(descriptor, 0)


def request_toggle(lock_path) -> bool:
    """Pede à tela aberta que volte ao foco ou feche; False se não há a quem pedir."""
    return _request(lock_path, TOGGLE_SIGNAL)


def request_raise(lock_path) -> bool:
    """Pede à tela aberta que volte ao foco, sem nunca fechá-la; False se não há a quem pedir."""
    return _request(lock_path, RAISE_SIGNAL)


def _request(lock_path, number) -> bool:
    pid = _owner(Path(lock_path))
    if pid is None or not _handles_signal(pid, number):
        return False
    try:
        os.kill(pid, number)
    except OSError:
        return False
    return True


def lock_in_use(path) -> bool:
    """Se alguém segura o `flock` do arquivo, sem tomá-lo nem por um instante.

    Tomar a trava para ver se está livre (o jeito de antes) fazia quem tentasse abrir a tela nesse instante
    concluir que ela já estava aberta. O `/proc/locks` mostra as travas sem mexer nelas; a comparação é pelo
    inode, porque o dispositivo que ele mostra pode diferir do `stat` (subvolumes do btrfs). Sem o
    `/proc/locks`, volta ao jeito antigo."""
    try:
        inode = os.stat(path).st_ino
    except OSError:
        return False
    try:
        with open("/proc/locks", encoding="ascii", errors="replace") as locks:
            table = locks.read()
    except OSError:
        return _taken_by_probe(path)
    for line in table.splitlines():
        fields = line.split()
        if "FLOCK" in fields and any(field.rsplit(":", 1)[-1] == str(inode) for field in fields if field.count(":") == 2):
            return True
    return False


def _taken_by_probe(path) -> bool:
    try:
        descriptor = os.open(path, os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(descriptor)       # fechar solta a trava, se ela foi tomada aqui
    return False


def _owner(path: Path) -> int | None:
    if not lock_in_use(path):
        return None         # lock livre: o pid no arquivo é de quem já saiu
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return None
    try:
        text = os.pread(descriptor, 20, 0)
    finally:
        os.close(descriptor)
    return int(text) if text.isdigit() and int(text) > 1 else None


def _handles_signal(pid: int, number: int) -> bool:
    try:
        status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in status.splitlines():
        if line.startswith("SigCgt:"):
            return bool(int(line.split()[1], 16) & (1 << (number - 1)))
    return False
