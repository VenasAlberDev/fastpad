"""Comandos e scripts do usuário, como os botões do modo mouse os rodam."""
import os
import shlex

import pytest

from system.user_tools import allow_running, run_command


def script(folder, text, mode=0o755):
    path = folder / "meu script.sh"
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


@pytest.mark.parametrize("first_line", ["#!/bin/sh\n", ""])
def test_script_roda_com_e_sem_a_linha_do_interpretador(tmp_path, first_line):
    path, output = script(tmp_path, first_line + 'echo "$1" > "$2"\nexit 3\n'), tmp_path / "saida"
    assert run_command(f"{shlex.quote(str(path))} ola {shlex.quote(str(output))}") == 3
    assert output.read_text(encoding="utf-8") == "ola\n"


def test_sem_permissao_falha_ate_ela_ser_dada(tmp_path):
    path = script(tmp_path, "exit 0\n", 0o640)
    with pytest.raises(PermissionError):
        run_command(shlex.quote(str(path)))
    allow_running(path)
    assert os.stat(path).st_mode & 0o777 == 0o740
    assert run_command(shlex.quote(str(path))) == 0
