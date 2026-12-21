"""Fechar ou detectar um app cujo comando é um interpretador (`python3 jogo.py`, `sh x.sh`, `wine`…).

Code review da 1.0.0-beta.1: `application_process_pids` casava só pelo nome do
executável, então `python3 jogo.py` casava com TODO processo `python3` do usuário, e fechar o app
mandava SIGTERM/SIGKILL a todos eles, inclusive ao monitor (ancestral do Launcher aberto por ele).
Processos reais, todos criados e encerrados pelo próprio teste.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from system import processes  # noqa: E402

PYTHON = os.path.realpath(sys.executable)
SLEEP = "import time; time.sleep(60)"


def alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[-1].split()[0]
    except OSError:
        return False
    return state not in ("Z", "X")


def wait_until(predicate, timeout=5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


@pytest.fixture
def procs():
    started: list[subprocess.Popen] = []

    def start(argv, **kwargs):
        proc = subprocess.Popen(argv, start_new_session=True, **kwargs)
        started.append(proc)
        assert wait_until(lambda: Path(f"/proc/{proc.pid}/cmdline").read_bytes().count(b"\0") >= len(argv))
        return proc

    yield start
    for proc in started:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


@pytest.fixture
def game(tmp_path) -> Path:
    script = tmp_path / "jogo.py"
    script.write_text(SLEEP + "\n", encoding="utf-8")
    return script


def test_app_python_com_script_nao_casa_com_outro_python(procs, game):
    app_proc = procs([PYTHON, str(game)])
    other = procs([PYTHON, "-c", SLEEP])
    pids = processes.application_process_pids({"command": f"{PYTHON} {game}"})
    assert app_proc.pid in pids
    assert other.pid not in pids


def test_script_no_campo_argumentos_tambem_identifica_o_app(procs, game):
    app_proc = procs([PYTHON, str(game)])
    other = procs([PYTHON, "-c", SLEEP])
    pids = processes.application_process_pids({"command": PYTHON, "arguments": str(game)})
    assert app_proc.pid in pids
    assert other.pid not in pids


def test_interpretador_sozinho_nao_identifica_nenhum_processo(procs):
    other = procs([PYTHON, "-c", SLEEP])
    assert other.pid not in processes.application_process_pids({"command": PYTHON})


def test_shell_com_script(procs, tmp_path):
    script = tmp_path / "jogo.sh"
    script.write_text("#!/bin/sh\nsleep 60\n", encoding="utf-8")
    app_proc = procs(["/bin/sh", str(script)])
    other = procs(["/bin/sh", "-c", "sleep 60"])
    pids = processes.application_process_pids({"command": f"/bin/sh {script}"})
    assert app_proc.pid in pids
    assert other.pid not in pids


def test_executavel_proprio_continua_casando_pelo_nome(procs, tmp_path):
    link = tmp_path / "meujogo"
    link.symlink_to(PYTHON)
    app_proc = procs([str(link), "-c", SLEEP])
    assert app_proc.pid in processes.application_process_pids({"command": str(link)})
    assert app_proc.pid in processes.application_process_pids({"command": "meujogo"})


def test_ancestral_de_quem_procura_nunca_e_o_app(tmp_path):
    """O processo que procura (Launcher) descende de um processo com o mesmo comando do app."""
    out = tmp_path / "pids.json"
    parent = tmp_path / "pai.py"
    parent.write_text(textwrap.dedent(f"""\
        import json, subprocess, sys
        code = '''
        import json, sys
        sys.path.insert(0, {str(ROOT / "src")!r})
        from system import processes
        print(json.dumps(processes.application_process_pids({{"command": {f"{PYTHON} {parent}"!r}}})))
        '''
        found = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
        open({str(out)!r}, "w").write(json.dumps({{"parent": __import__("os").getpid(),
                                                   "found": json.loads(found.stdout)}}))
        """), encoding="utf-8")
    subprocess.run([PYTHON, str(parent)], check=True, timeout=30)
    result = json.loads(out.read_text())
    assert result["parent"] not in result["found"]


def test_fechar_app_python_nao_derruba_outro_python(procs, game):
    app_proc = procs([PYTHON, str(game)])
    other = procs([PYTHON, "-c", SLEEP])
    processes.close_application_processes({"command": f"{PYTHON} {game}"}, kill_children=True, grace=0.5)
    assert wait_until(lambda: not alive(app_proc.pid))
    time.sleep(0.2)
    assert alive(other.pid)
