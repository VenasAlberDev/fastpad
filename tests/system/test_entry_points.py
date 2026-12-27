"""Os dois programas rodam pelo caminho do arquivo, como nos scripts de /usr/bin."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src"
PROGRAMS = ("monitor_main", "config_main")


@pytest.mark.parametrize("program", PROGRAMS)
def test_roda_pelo_caminho_sem_achar_modulos_da_pasta_atual(tmp_path, program):
    for name in ("app_info", "config", "input"):
        (tmp_path / f"{name}.py").write_text("raise SystemExit('módulo da pasta atual')\n", encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    code = ("import json, os, runpy, sys\n"
            "path = sys.argv[1]\n"
            "sys.path[0] = os.path.dirname(path)\n"              # o que o Python faz com `python3 arquivo.py`
            "runpy.run_path(path, run_name='programa')\n"
            "print(json.dumps([sys.path, os.environ.get('PYTHONPATH')]))\n")
    result = subprocess.run([sys.executable, "-c", code, str(PACKAGE / f"{program}.py")],
                            capture_output=True, text=True, cwd=tmp_path, env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    path, pythonpath = json.loads(result.stdout.splitlines()[-1])
    assert path[0] == str(PACKAGE)
    assert str(tmp_path) not in path
    assert pythonpath is None                                     # os aplicativos abertos herdam o ambiente
    result = subprocess.run([sys.executable, str(PACKAGE / f"{program}.py"), "--help"],
                            capture_output=True, text=True, cwd=tmp_path, env=env)
    assert result.returncode == 0 and "--input-mode" in result.stdout, result.stdout + result.stderr


def test_a_tela_de_login_fora_do_lightdm_sai_com_erro(tmp_path):
    """É o código de saída que faz a tela de login original assumir (`login-screen.sh`)."""
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    ready = tmp_path / "pronta"
    result = subprocess.run([sys.executable, str(PACKAGE / "login_main.py"), "--ready", str(ready)],
                            capture_output=True, text=True, cwd=tmp_path, env=env, timeout=30)
    assert result.returncode == 1 and "The login screen could not open" in result.stderr
    assert not ready.exists()


def test_nada_em_src_esconde_um_modulo_da_biblioteca_padrao():
    """Os módulos ficam soltos em src/, que no sys.path vem antes da biblioteca padrão."""
    names = {path.stem for path in PACKAGE.iterdir() if path.suffix == ".py" or path.is_dir()}
    assert names & set(sys.stdlib_module_names) == set()


@pytest.mark.parametrize("script", ["uninstall.sh", "tools/install-manual.sh",
                                    "debian/usr/lib/fastpad/package-session-hook.sh"])
def test_scripts_reconhecem_os_processos_do_programa(script):
    text = (ROOT / script).read_text(encoding="utf-8")
    [pattern] = re.findall(r"pgrep -u \S+(?: -u\)\")? -f '([^']+)'", text) or re.findall(r"-f '([^']+)'", text)
    prefix = "/usr/bin/python3 " + ("/usr/lib" if "debian" in script else "/usr/local/lib") + "/fastpad/"
    names = ["monitor_main.py"]
    if script != "tools/install-manual.sh":                        # ali só interessa se o monitor já roda
        names += ["config_main.py"]
    for name in names:
        assert subprocess.run(["grep", "-Eq", pattern], input=prefix + name, text=True).returncode == 0, name
    assert subprocess.run(["grep", "-Eq", pattern], input="/usr/bin/python3 /home/x/main.py", text=True).returncode == 1
