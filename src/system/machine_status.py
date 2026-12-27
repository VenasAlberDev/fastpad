"""Bateria do computador e rede, lidas do kernel: a tela de login não tem a sessão de ninguém a quem perguntar."""
from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

POWER, NETWORK = Path("/sys/class/power_supply"), Path("/sys/class/net")


class Battery(NamedTuple):
    level: int                  # 0 a 100
    charging: bool = False


def _read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _entries(folder):
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def battery(folder=POWER) -> Battery | None:
    """None sem bateria. A de um controle ou mouse tem `scope` Device e não conta."""
    for supply in _entries(folder):
        if _read(supply / "type") == "Battery" and _read(supply / "scope") != "Device":
            level = _read(supply / "capacity")
            if level.isdigit():
                return Battery(int(level), _read(supply / "status") == "Charging")
    return None


def connected(folder=NETWORK) -> bool:
    """Uma placa de rede de verdade com enlace (as virtuais, de contêineres e máquinas virtuais, não têm `device`)."""
    return any(_read(card / "operstate") == "up" for card in _entries(folder) if (card / "device").exists())
