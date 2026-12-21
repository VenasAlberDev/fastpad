"""Beta.15 (L2): a ajuda e os erros de opção dos dois programas saem num idioma só.

Os textos do próprio argparse ("usage", "options", "show this help message and exit", os erros) passam pela tradução
do programa (`i18n.translate_argparse`), porque o Python do sistema não os traduz para pt_BR. Cada caso roda o
programa num processo próprio, sem tela (`--help` e erro de opção saem antes de abrir janela).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROGRAMS = {"monitor_main": "fastpad-monitor", "config_main": "fastpad-config"}
ACCENTED = re.compile("[ãçéêíóõúâáà]")
ENGLISH_ARGPARSE = ("usage:", "options:", "show this help", "show program's version", "error:", "invalid choice")


def run(program: str, language: str, *args: str) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items()
           if key not in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG", "DISPLAY", "WAYLAND_DISPLAY")}
    env.update(LANGUAGE=language, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, str(ROOT / "src" / f"{program}.py"), *args],
                          capture_output=True, text=True, env=env)


@pytest.mark.parametrize("program", PROGRAMS)
def test_ajuda_em_portugues_sem_texto_do_argparse_em_ingles(program):
    result = run(program, "pt_BR", "--help")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(f"uso: {PROGRAMS[program]} "), result.stdout
    assert "\nopções:\n" in result.stdout
    assert "mostra esta ajuda e sai" in result.stdout
    for text in ENGLISH_ARGPARSE:
        assert text not in result.stdout, text


@pytest.mark.parametrize("program", PROGRAMS)
def test_ajuda_em_ingles_sem_portugues(program):
    result = run(program, "en", "--help")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(f"usage: {PROGRAMS[program]} "), result.stdout
    assert "show this help message and exit" in result.stdout
    assert not ACCENTED.search(result.stdout), result.stdout


def test_versao_do_monitor_traduzida_na_ajuda():
    assert "mostra a versão do programa e sai" in run("monitor_main", "pt_BR", "--help").stdout


@pytest.mark.parametrize("program", PROGRAMS)
@pytest.mark.parametrize("language, expected", [
    ("pt_BR", "erro: argumento --input-mode: escolha inválida: 'mouse' (escolha entre 'keyboard', 'gamepad')"),
    ("en", "error: argument --input-mode: invalid choice: 'mouse' (choose from 'keyboard', 'gamepad')"),
])
def test_erro_de_opcao_no_idioma_do_sistema(program, language, expected):
    result = run(program, language, "--input-mode", "mouse")
    assert result.returncode == 2
    assert expected in result.stderr, result.stderr
    assert result.stderr.startswith("uso: " if language == "pt_BR" else "usage: "), result.stderr


@pytest.mark.parametrize("language, expected", [("pt_BR", "argumentos não reconhecidos: --nada"),
                                                ("en", "unrecognized arguments: --nada")])
def test_opcao_desconhecida_no_idioma_do_sistema(language, expected):
    result = run("config_main", language, "--nada")
    assert result.returncode == 2
    assert expected in result.stderr, result.stderr
