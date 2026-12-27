"""O serviço numa sessão nova: o monitor que o systemd religou entre duas sessões não serve para ela.

Religado antes do login, ele tem a credencial de tela da sessão anterior e a leitura do controle e do teclado negada, e não
tenta de novo. `systemctl` falso, que guarda o estado: nada chega ao systemd de quem roda os testes.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

SYSTEMCTL = r"""#!/bin/sh
# O bastante do systemd: `start` e `enable --now` não tocam num serviço ativo; `restart` troca o processo.
shift
now=0
for arg in "$@"; do [ "$arg" = --now ] && now=1; done
case "$1" in
    show-environment) echo DISPLAY=:0 ;;
    start) [ -s "$STATE" ] || echo novo > "$STATE" ;;
    enable) [ "$now" -eq 0 ] || [ -s "$STATE" ] || echo novo > "$STATE" ;;
    restart) echo novo > "$STATE" ;;
    show) case "$*" in *ActiveState*) echo active ;; *) echo running ;; esac ;;
esac
"""


def start_scripts(folder: Path) -> dict[str, Path]:
    destdir = folder / "destdir"
    subprocess.run(["sh", str(ROOT / "tools/install-manual.sh"), str(ROOT)], check=True, capture_output=True,
                   env=dict(os.environ, DESTDIR=str(destdir)))
    return {"pacote": ROOT / "debian/usr/lib/fastpad/start-service.sh",
            "manual": destdir / "usr/local/lib/fastpad/start-service.sh"}


@pytest.mark.parametrize("installation", ["pacote", "manual"])
@pytest.mark.parametrize("before", ["da sessão anterior", ""], ids=["religado-entre-sessoes", "parado"])
def test_sessao_nova_tem_um_monitor_novo(tmp_path, installation, before):
    source = start_scripts(tmp_path)[installation].read_text(encoding="utf-8")
    if installation == "manual" and "systemctl" not in source:
        pytest.skip("sem systemd: a instalação manual inicia o monitor direto")
    systemctl = tmp_path / "bin" / "systemctl"
    systemctl.parent.mkdir()
    systemctl.write_text(SYSTEMCTL, encoding="utf-8")
    systemctl.chmod(0o755)
    script = tmp_path / "start-service.sh"      # fora de /usr/lib: não procura o AppImage
    script.write_text(source.replace("/usr/bin/systemctl", "systemctl")
                      .replace('[ ! -S "${XDG_RUNTIME_DIR}/bus" ]', "false"), encoding="utf-8")
    state = tmp_path / "monitor"
    state.write_text(before, encoding="utf-8")
    result = subprocess.run(["sh", str(script)], capture_output=True, text=True, timeout=30,
                            env=dict(os.environ, PATH=f"{systemctl.parent}:{os.environ['PATH']}", STATE=str(state),
                                     DISPLAY=":0", XDG_RUNTIME_DIR=str(tmp_path)))
    assert result.returncode == 0, result.stderr
    assert state.read_text(encoding="utf-8").strip() == "novo"


def test_monitor_sem_acesso_a_tela_sai_em_vez_de_ficar_sem_responder():
    """A tela está no ambiente, mas não aceita a conexão: sai com erro, e a sessão seguinte inicia outro."""
    env = dict(os.environ, DISPLAY=":987", PYTHONDONTWRITEBYTECODE="1")
    env.pop("WAYLAND_DISPLAY", None)
    try:
        result = subprocess.run([sys.executable, str(ROOT / "src/monitor_main.py")], capture_output=True, text=True,
                                timeout=20, env=env)
    except subprocess.TimeoutExpired:
        pytest.fail("o monitor continuou rodando sem tela")
    assert result.returncode == 1, result.stderr
