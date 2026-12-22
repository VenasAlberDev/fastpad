"""Leitura e desbloqueio de *soft-block* de Bluetooth em `/dev/rfkill` (1.1.0).

No Linux Mint 22.2 (`70-uaccess.rules`), a sessão ativa recebe ACL `uaccess` em `/dev/rfkill`,
permitindo consultar o estado e remover *soft-block* sem `sudo` nem `pkexec`. Quando a chave
física/BIOS impõe *hard-block*, a escrita não o desfaz e o estado continua `hard_blocked=True`.
"""
from __future__ import annotations

import os
import struct
from dataclasses import dataclass
from pathlib import Path

DEV_RFKILL = Path("/dev/rfkill")

# ABI `struct rfkill_event` de `<linux/rfkill.h>` (`__u32 idx; __u8 type, op, soft, hard;`).
RFKILL_EVENT_STRUCT = struct.Struct("=IBBBB")
RFKILL_TYPE_BLUETOOTH = 2
RFKILL_OP_ADD = 0
RFKILL_OP_DEL = 1
RFKILL_OP_CHANGE = 2
RFKILL_OP_CHANGE_ALL = 3


@dataclass(frozen=True)
class RfkillState:
    soft_blocked: bool = False
    hard_blocked: bool = False


def read_bluetooth_rfkill(dev_path: Path | str = DEV_RFKILL) -> RfkillState:
    """Lê os eventos atuais de `/dev/rfkill` e resume os switches `RFKILL_TYPE_BLUETOOTH`."""
    try:
        fd = os.open(os.fspath(dev_path), os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return RfkillState()
    switches: dict[int, tuple[bool, bool]] = {}
    size = RFKILL_EVENT_STRUCT.size
    try:
        while True:
            try:
                chunk = os.read(fd, size)
            except BlockingIOError:
                break
            except OSError:
                break
            if len(chunk) < size:
                break
            idx, rtype, op, soft, hard = RFKILL_EVENT_STRUCT.unpack(chunk[:size])
            if rtype != RFKILL_TYPE_BLUETOOTH:
                continue
            if op == RFKILL_OP_DEL:
                switches.pop(idx, None)
            elif op in (RFKILL_OP_ADD, RFKILL_OP_CHANGE):
                switches[idx] = (bool(soft), bool(hard))
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
    if not switches:
        return RfkillState()
    return RfkillState(
        soft_blocked=any(soft for soft, _hard in switches.values()),
        hard_blocked=any(hard for _soft, hard in switches.values()),
    )


def unblock_bluetooth_soft(dev_path: Path | str = DEV_RFKILL) -> bool:
    """Envia `RFKILL_OP_CHANGE_ALL` (`soft=0`) para Bluetooth em `/dev/rfkill`; False se falhar."""
    payload = RFKILL_EVENT_STRUCT.pack(0, RFKILL_TYPE_BLUETOOTH, RFKILL_OP_CHANGE_ALL, 0, 0)
    try:
        fd = os.open(os.fspath(dev_path), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        written = os.write(fd, payload)
        return written == len(payload)
    except OSError:
        return False
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
