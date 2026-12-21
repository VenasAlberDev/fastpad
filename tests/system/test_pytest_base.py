"""A base do pytest isola o sistema real e torna visível a falta de servidor X."""
from __future__ import annotations

import os
import pwd
import shutil
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1] / "support"     # onde fica o gui_support
REAL_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)  # HOME já foi isolado pelo conftest


def _env_without_x_server(tmp_path: Path) -> dict[str, str]:
    """PATH sem Xvfb/Xephyr (só um link para o Python) e sem DISPLAY nem GAMEPAD_TEST_DISPLAY."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "python3").symlink_to(sys.executable)
    env = {k: v for k, v in os.environ.items()
           if k not in ("DISPLAY", "WAYLAND_DISPLAY", "GAMEPAD_TEST_DISPLAY")}
    env["PATH"] = str(bin_dir)
    return env


def _gui_test_file(tmp_path: Path) -> Path:
    path = tmp_path / "test_fake_gui.py"
    path.write_text(textwrap.dedent(f"""\
        import sys
        sys.path.insert(0, {str(TESTS)!r})
        import gui_support

        HOME = gui_support.bootstrap()


        def test_nunca_roda():
            raise AssertionError("o teste de GUI rodou sem servidor X")
        """), encoding="utf-8")
    return path


def test_sem_servidor_x_o_arquivo_de_gui_vira_skip_visivel(tmp_path):
    test_file = _gui_test_file(tmp_path)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", str(test_file)],
        cwd=tmp_path, env=_env_without_x_server(tmp_path), capture_output=True, text=True, timeout=60)
    output = proc.stdout + proc.stderr
    assert proc.returncode in (0, 5), output   # 5: pytest não achou teste para rodar (módulo pulado)
    assert "1 skipped" in output, output
    assert "nenhum servidor X de teste disponível" in output, output
    assert "passed" not in output, output


def test_sem_servidor_x_o_script_de_gui_falha_em_vez_de_passar(tmp_path):
    test_file = _gui_test_file(tmp_path)
    proc = subprocess.run([sys.executable, str(test_file)], cwd=tmp_path,
                          env=_env_without_x_server(tmp_path), capture_output=True, text=True, timeout=60)
    assert proc.returncode != 0
    assert "SKIP (falha)" in proc.stderr


def test_home_e_xdg_nao_apontam_para_o_sistema_real():
    for name in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME"):
        value = Path(os.environ[name]).resolve()
        assert value != REAL_HOME.resolve(), name
        assert REAL_HOME.resolve() / ".config" not in (value, *value.parents), name
    assert os.environ["XDG_RUNTIME_DIR"] != f"/run/user/{os.getuid()}"
    assert "DISPLAY" not in os.environ and "WAYLAND_DISPLAY" not in os.environ


def test_alteracao_de_ambiente_num_teste_1_de_2():
    os.environ["GAMEPAD_TEST_VAZAMENTO"] = "1"
    os.environ["HOME"] = "/nao/existe"


def test_alteracao_de_ambiente_nao_vaza_para_o_teste_2_de_2():
    assert "GAMEPAD_TEST_VAZAMENTO" not in os.environ
    assert os.environ["HOME"] != "/nao/existe"


def test_fixture_display_usa_um_unico_servidor_x_por_processo(display):
    import gui_support

    assert display.startswith(":")
    assert os.environ["DISPLAY"] == display
    assert gui_support.start_display() == display


def _alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@pytest.mark.skipif(not shutil.which("Xvfb"), reason="sem Xvfb")
@pytest.mark.parametrize("how", [signal.SIGKILL, signal.SIGTERM])
def test_teste_interrompido_nao_deixa_servidor_x_aberto(how):
    """O `atexit` não roda quando o processo é morto por um sinal: 21 Xvfb ficaram abertos assim."""
    code = (f"import sys, time; sys.path.insert(0, {str(TESTS)!r}); import gui_support; "
            "gui_support.start_display(); print(gui_support._children[0].pid, flush=True); time.sleep(60)")
    env = {k: v for k, v in os.environ.items() if k != "GAMEPAD_TEST_DISPLAY"}
    with subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.PIPE, text=True) as proc:
        server = int(proc.stdout.readline())
        assert _alive(server)
        proc.send_signal(how)
        proc.wait(timeout=10)
    deadline = time.monotonic() + 5
    while _alive(server) and time.monotonic() < deadline:
        time.sleep(0.05)
    left = _alive(server)
    if left:
        os.kill(server, signal.SIGTERM)
    assert not left, f"o Xvfb {server} continuou aberto"
