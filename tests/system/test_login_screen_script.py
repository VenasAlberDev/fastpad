"""`login-screen.sh`: a tela original assume sempre que a do FastPad falhar."""
import os
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "src/resources/setup/login-screen.sh"


@pytest.fixture
def run(tmp_path):
    def go(body, limit="1", mode=(), original=""):
        """`body`: o que a tela do FastPad faz; $3 é o arquivo de aviso e, com "button", $5 é o processo da original e $7, o
        arquivo criado antes de fechá-la. `original`: o que ela faz depois de aberta."""
        for name, text in (("python3", body), ("original", f'echo "original aberta"\n{original}')):
            (tmp_path / name).write_text(f"#!/bin/bash\n{text}\n")
            (tmp_path / name).chmod(0o755)
        env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(tmp_path),
               "FASTPAD_ORIGINAL_GREETER": "original", "FASTPAD_LOGIN_LIMIT": limit}
        result = subprocess.run(["/bin/sh", SCRIPT, *mode], env=env, capture_output=True, text=True, timeout=20)
        assert not list(tmp_path.glob("fastpad-login-*"))
        return result.stdout.strip()
    return go


def test_login_feito_nao_abre_a_original(run):
    assert run('touch "$3"; exit 0') == ""


@pytest.mark.parametrize("body", ["exit 1", 'touch "$3"; kill -SEGV $$', "exec sleep 15"],
                         ids=["não abre", "cai depois de aparecer", "trava antes de aparecer"])
def test_falha_abre_a_original(run, body):
    assert run(body) == "original aberta"


def test_tela_que_apareceu_nao_tem_prazo(run):
    assert run('touch "$3"; sleep 2.5; exit 0') == ""


# --- a original primeiro ------------------------------------------------------------------------------------
BUTTON, OPEN = ("button",), "exec sleep 6"
TAKE = 'touch "$7"; kill $5; '


def test_quem_entra_pela_original_fecha_a_espera(run, tmp_path):
    assert run(f"echo $$ > {tmp_path}/espera; exec sleep 15", mode=BUTTON, original="sleep 0.5") == "original aberta"
    with pytest.raises(ProcessLookupError):
        os.kill(int((tmp_path / "espera").read_text()), 0)


def test_no_botao_a_do_fastpad_entra_no_lugar(run):
    assert run(TAKE + 'touch "$3"; sleep 1.5; exit 0', mode=BUTTON, original=OPEN) == "original aberta"


def test_sem_o_nosso_programa_a_original_continua_a_mesma(run):
    assert run("exit 1", mode=BUTTON, original="sleep 1.5; echo entrou").split("\n") == ["original aberta", "entrou"]


@pytest.mark.parametrize("body", ["exit 1", 'touch "$3"; kill -SEGV $$', "exec sleep 15"],
                         ids=["não abre", "cai depois de aparecer", "trava antes de aparecer"])
def test_falha_depois_de_fechar_a_original_a_abre_de_novo(run, tmp_path, body):
    """Só a primeira é fechada; a segunda termina sozinha."""
    once = f"[ ! -e {tmp_path}/ja ] || exit 0; touch {tmp_path}/ja; {OPEN}"
    assert run(TAKE + body, mode=BUTTON, original=once).split("\n") == ["original aberta"] * 2


def test_o_botao_de_volta_traz_a_original_e_a_espera(run, tmp_path):
    body = f"echo espera $8 >> {tmp_path}/vezes; [ $(wc -l < {tmp_path}/vezes) = 2 ] || {{ {TAKE} touch \"$3\"; exit 10; }}; exec sleep 15"
    once = f"[ ! -e {tmp_path}/ja ] || {{ sleep 0.5; exit 0; }}; touch {tmp_path}/ja; {OPEN}"
    assert run(body, mode=BUTTON, original=once).split("\n") == ["original aberta"] * 2
    assert (tmp_path / "vezes").read_text().split("\n")[:-1] == ["espera", "espera --back"]


def test_o_lightdm_encerra_tudo(tmp_path):
    for name in ("python3", "original"):
        (tmp_path / name).write_text(f"#!/bin/bash\necho $$ > {tmp_path}/{name}.pid\nexec sleep 15\n")
        (tmp_path / name).chmod(0o755)
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(tmp_path), "FASTPAD_ORIGINAL_GREETER": "original"}
    script = subprocess.Popen(["/bin/sh", SCRIPT, "button"], env=env)
    end = time.monotonic() + 10
    pids = []
    while len(pids) < 2 and time.monotonic() < end:
        pids = [int(path.read_text()) for path in tmp_path.glob("*.pid") if path.read_text().strip()]
        time.sleep(0.02)
    script.terminate()
    assert script.wait(10) == 0
    for pid in pids:
        while Path(f"/proc/{pid}").exists() and time.monotonic() < end:
            time.sleep(0.02)
        assert not Path(f"/proc/{pid}").exists()
