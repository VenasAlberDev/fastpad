"""Apoio aos testes que preparam o `config.json` do HOME isolado."""
from __future__ import annotations

import json

import paths
from config import schema


def write_config(data) -> None:
    """Grava o JSON como está, sem normalizar: é o programa, ao ler, que precisa tratar o conteúdo."""
    path = paths.config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def sample_config() -> dict:
    """Configuração completa de exemplo: dois aplicativos e a tecla Nitro (os padrões até a beta.2)."""
    return schema.normalize({
        "config_version": schema.CONFIG_VERSION, "debug_logging": True, "launcher_hotkey_code": 148,
        "applications": [
            {"name": "Heroic", "command": "/usr/bin/heroic", "arguments": "--console"},
            {"name": "Steam (Big Picture)", "command": "steam", "arguments": "-bigpicture"}]})
