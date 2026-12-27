"""O que o usuário escolheu para a TV, gravado: `Settings`, do contrato."""
from __future__ import annotations

from dataclasses import asdict

from ..tv_contract import INPUTS, Settings
from . import files

def load_settings() -> Settings:
    data = files.read(files.path_of("settings.json"))
    monitor, number = data.get("monitor"), data.get("input")
    return Settings(data.get("automatic") is True, monitor if isinstance(monitor, str) else "",
                    number if type(number) is int and number in INPUTS else 1)


def save_settings(settings: Settings) -> None:
    files.write(files.path_of("settings.json"), asdict(settings))
