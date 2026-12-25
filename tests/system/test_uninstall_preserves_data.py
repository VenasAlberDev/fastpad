"""1.0.0-beta.2: desinstalar nunca apaga os dados do usuário.

Corrige dois achados do code review da 1.0.0-beta.1: o hook do pacote e o `uninstall.sh` apagavam
`~/.config/fastpad` e `~/.local/state/fastpad` de todos os usuários, e
o `exit 1` depois da verificação rodava dentro de `list_local_users | while …`, num subshell, e não
interrompia a remoção).

Os scripts rodam de verdade, num HOME falso, com `getent`, `runuser`, `pgrep`, `ps`, `sleep`, `sudo`,
`apt-get` e `dpkg-query` substituídos por dublês no PATH. O usuário falso tem uid sem barramento de
sessão, então nenhum `systemctl --user` real é chamado; a instalação manual usa `DESTDIR`.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "debian/usr/lib/fastpad/package-session-hook.sh"
FAKE_UID = 1999
DATA = (".config/fastpad/config.json", ".config/fastpad/known_devices.json",
        ".local/state/fastpad/fastpad.log")


def stub(directory: Path, name: str, body: str) -> None:
    path = directory / name
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)


class Sandbox:
    def __init__(self, tmp_path: Path, pids: str = "", ps_cmd: str = ""):
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.bin = tmp_path / "bin"
        self.calls = tmp_path / "calls.log"
        self.bin.mkdir(parents=True)
        self.calls.touch()
        for rel in DATA:
            path = self.home / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("dado do usuário\n", encoding="utf-8")
        entry = f"gpltest:x:{FAKE_UID}:{FAKE_UID}::{self.home}:/bin/sh"
        log = f'echo "$(basename "$0") $*" >> "{self.calls}"\n'
        stub(self.bin, "getent", log + f'''[ "$1" = passwd ] || exit 2
case "${{2:-}}" in ""|gpltest|{FAKE_UID}) echo "{entry}" ;; *) exit 2 ;; esac
''')
        stub(self.bin, "runuser", log + "exit 0\n")
        stub(self.bin, "pgrep", log + (f'echo "{pids}"\n' if pids else "exit 1\n"))
        stub(self.bin, "ps", log + f'echo "{ps_cmd}"\n')
        stub(self.bin, "sleep", "exit 0\n")
        stub(self.bin, "sudo", log + 'exec "$@"\n')
        stub(self.bin, "systemctl", log + "exit 0\n")   # nunca o systemctl real (polkit, daemon-reload)

    def env(self, **extra) -> dict:
        env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", HOME=str(self.home),
                   PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(self.tmp))
        env.update(extra)
        return env

    def run(self, *args, **extra) -> subprocess.CompletedProcess:
        return subprocess.run(["sh", *map(str, args)], capture_output=True, text=True, env=self.env(**extra))

    def log(self) -> str:
        return self.calls.read_text(encoding="utf-8")

    def assert_data_intact(self):
        for rel in DATA:
            path = self.home / rel
            assert path.is_file(), f"dado do usuário apagado: {rel}"
            assert path.read_text(encoding="utf-8") == "dado do usuário\n", rel


# --- hook do pacote (prerm remove/upgrade) ----------------------------------------------------

def test_hook_remove_preserva_os_dados_do_usuario(tmp_path):
    box = Sandbox(tmp_path)
    result = box.run(HOOK, "remove")
    assert result.returncode == 0, result.stdout + result.stderr
    box.assert_data_intact()


def test_hook_upgrade_preserva_os_dados_do_usuario(tmp_path):
    box = Sandbox(tmp_path)
    result = box.run(HOOK, "upgrade")
    assert result.returncode == 0, result.stdout + result.stderr
    box.assert_data_intact()


@pytest.mark.parametrize("program", ["monitor_main.py", "config_main.py"])
def test_hook_remove_interrompe_quando_um_processo_do_app_sobrevive(tmp_path, program):
    """Nº 10: antes o `exit 1` ficava num subshell e a remoção seguia mesmo com o processo vivo."""
    box = Sandbox(tmp_path, pids="2147480000",   # pid inexistente: o kill falha, o pgrep continua vendo
                  ps_cmd=f"/usr/bin/python3 /usr/lib/fastpad/{program}")
    result = box.run(HOOK, "remove")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "2147480000" in result.stdout + result.stderr
    box.assert_data_intact()


def detached_sleep() -> int:
    """`sleep` que não é filho do pytest: ao morrer é recolhido pelo init e não vira zumbi."""
    out = subprocess.run(["sh", "-c", "sleep 300 >/dev/null 2>&1 & echo $!"], check=True,
                         capture_output=True, text=True).stdout
    return int(out)


def alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state != "Z"


@pytest.mark.parametrize("program", ["monitor_main.py", "config_main.py"])
def test_hook_remove_encerra_o_processo_do_app(tmp_path, program):
    pid = detached_sleep()
    try:
        box = Sandbox(tmp_path, ps_cmd=f"/usr/bin/python3 /usr/lib/fastpad/{program}")
        # o pgrep falso só vê o pid enquanto ele existe (e não é zumbi)
        stub(box.bin, "pgrep", f'[ -d /proc/{pid} ] && ! grep -q ") Z" /proc/{pid}/stat && echo {pid} || exit 1\n')
        result = box.run(HOOK, "remove")
        assert result.returncode == 0, result.stdout + result.stderr
        assert not alive(pid), "o processo do app continuou vivo"
    finally:
        if alive(pid):
            os.kill(pid, 9)


def test_hook_nao_mata_processo_que_nao_e_do_app(tmp_path):
    victim = subprocess.Popen(["sleep", "300"])
    try:
        box = Sandbox(tmp_path, pids=str(victim.pid), ps_cmd="/usr/bin/python3 /home/x/outro/config_main.py")
        result = box.run(HOOK, "remove")
        assert result.returncode == 0, result.stdout + result.stderr
        assert victim.poll() is None, "matou um processo que não é do FastPad"
    finally:
        victim.kill()
        victim.wait()


def test_hook_start_para_quando_o_servico_nao_inicia(tmp_path):
    sessions = [b for b in Path("/run/user").glob("[0-9]*/bus")
                if b.is_socket() and 1000 <= int(b.parent.name) < 60000]
    if not sessions:
        pytest.skip("sem barramento de sessão em /run/user: o laço start não tem o que percorrer")
    uid = sessions[0].parent.name
    box = Sandbox(tmp_path)
    entry = f"gpltest:x:{uid}:{uid}::{box.home}:/bin/sh"
    stub(box.bin, "getent", f'[ "$1" = passwd ] && echo "{entry}"\n')
    stub(box.bin, "runuser", f'echo "runuser $*" >> "{box.calls}"\nexit 1\n')   # start-service falha
    result = box.run(HOOK, "start")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "start-service.sh" in box.log()
    box.assert_data_intact()


# --- uninstall.sh ----------------------------------------------------------------------------------

def dpkg_query_stub(box: Sandbox, state_file: Path, version: str = "1.0.0~beta.2") -> None:
    """Status lido de `state_file` (ausente = não instalado); Version fixa enquanto instalado."""
    stub(box.bin, "dpkg-query", f'''echo "dpkg-query $*" >> "{box.calls}"
[ -s "{state_file}" ] || exit 1
case "$*" in
    *Version*) printf '%s' '{version}' ;;
    *) cat "{state_file}" ;;
esac
''')


def test_uninstall_pelo_apt_usa_remove_e_preserva_os_dados(tmp_path):
    box = Sandbox(tmp_path)
    state = tmp_path / "dpkg-state"
    state.write_text("installed", encoding="utf-8")
    dpkg_query_stub(box, state)
    stub(box.bin, "apt-get", f'echo "apt-get $*" >> "{box.calls}"\nrm -f "{state}"\n')
    result = box.run(ROOT / "uninstall.sh")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "apt-get remove fastpad" in box.log()
    assert "purge" not in box.log()
    box.assert_data_intact()


def test_uninstall_pelo_apt_falha_se_o_pacote_continua_instalado(tmp_path):
    box = Sandbox(tmp_path)
    state = tmp_path / "dpkg-state"
    state.write_text("installed", encoding="utf-8")
    dpkg_query_stub(box, state)
    stub(box.bin, "apt-get", f'echo "apt-get $*" >> "{box.calls}"\n')   # não remove nada
    result = box.run(ROOT / "uninstall.sh")
    assert result.returncode == 1, result.stdout + result.stderr
    box.assert_data_intact()


def test_uninstall_sem_instalacao_nao_apaga_nada(tmp_path):
    box = Sandbox(tmp_path)
    dpkg_query_stub(box, tmp_path / "nenhum")
    stub(box.bin, "apt-get", f'echo "apt-get $*" >> "{box.calls}"\n')
    result = box.run(ROOT / "uninstall.sh", DESTDIR=str(tmp_path / "vazio"))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "apt-get" not in box.log()
    box.assert_data_intact()


def test_instalacao_manual_e_removida_pelo_uninstall_instalado_e_preserva_os_dados(tmp_path):
    box = Sandbox(tmp_path)
    dpkg_query_stub(box, tmp_path / "nenhum")
    destdir = tmp_path / "destdir"
    installed = box.run(ROOT / "tools/install-manual.sh", ROOT, DESTDIR=str(destdir))
    assert installed.returncode == 0, installed.stdout + installed.stderr
    manifest = destdir / "usr/local/share/fastpad/install-manifest.txt"
    entries = manifest.read_text(encoding="utf-8").split()
    assert "/usr/local/lib/fastpad/uninstall.sh" in entries
    wrapper = (destdir / "usr/local/bin/fastpad-uninstall").read_text(encoding="utf-8")
    assert "/usr/local/lib/fastpad/uninstall.sh" in wrapper

    # O `--check` do fim da instalação real roda como root e o Python grava __pycache__ ao lado dos
    # módulos, fora do manifesto: não pode impedir a remoção da pasta.
    lib = destdir / "usr/local/lib/fastpad"
    for folder in {(destdir / e.lstrip("/")).parent for e in entries if e.endswith(".py")}:
        assert folder == lib or lib in folder.parents
        (folder / "__pycache__").mkdir()
        (folder / "__pycache__" / "modulo.cpython-312.pyc").write_bytes(b"x")

    # o desinstalador copiado para /usr/local/lib é o que roda, como faria o atalho do menu
    result = box.run(destdir / "usr/local/lib/fastpad/uninstall.sh", DESTDIR=str(destdir))
    assert result.returncode == 0, result.stdout + result.stderr
    for entry in entries:
        assert not (destdir / entry.lstrip("/")).exists(), f"sobrou {entry}"
    assert not (destdir / "usr/local/lib/fastpad").exists()
    assert not manifest.exists()
    box.assert_data_intact()


def test_uninstall_manual_nao_apaga_arquivo_alheio_na_pasta_do_app(tmp_path):
    """A limpeza de subpastas só tira bytecode e pastas vazias; o resto fica, com aviso."""
    box = Sandbox(tmp_path)
    dpkg_query_stub(box, tmp_path / "nenhum")
    destdir = tmp_path / "destdir"
    assert box.run(ROOT / "tools/install-manual.sh", ROOT, DESTDIR=str(destdir)).returncode == 0
    lib = destdir / "usr/local/lib/fastpad"
    foreign = lib / "input" / "anotacao.txt"
    foreign.write_text("do usuário\n", encoding="utf-8")
    result = box.run(lib / "uninstall.sh", DESTDIR=str(destdir))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "AVISO" in result.stdout
    assert foreign.read_text(encoding="utf-8") == "do usuário\n"
    assert [p for p in lib.rglob("*") if p.is_file()] == [foreign]


# --- critério -----------------------------------------------------------------------------------------

def shell_scripts() -> list[Path]:
    found = [p for p in ROOT.rglob("*.sh") if ".git" not in p.parts
             and ROOT / "dev/worktrees" not in p.parents]
    found += [ROOT / "debian/DEBIAN" / n for n in ("preinst", "postinst", "prerm", "postrm", "config")
              if (ROOT / "debian/DEBIAN" / n).exists()]
    return found


def test_nenhum_script_tem_rm_sobre_os_dados_do_usuario():
    data = re.compile(r"\.config/fastpad|\.local/state/fastpad")
    for script in shell_scripts():
        for number, line in enumerate(script.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\brm\b", line) and data.search(line):
                pytest.fail(f"{script.relative_to(ROOT)}:{number}: {line.strip()}")


def test_um_desinstalador_so_e_sem_limpeza_de_prototipos():
    assert not (ROOT / "uninstall-manual.sh").exists()
    assert not (ROOT / "cleanup-legacy-user.sh").exists()
    for script in shell_scripts():
        text = script.read_text(encoding="utf-8")
        assert ".local/share/controller-launcher" not in text, script.relative_to(ROOT)
        assert "controller-launcher.service" not in text, script.relative_to(ROOT)


def test_reinstalacao_manual_remove_o_que_saiu_do_manifesto(tmp_path):
    """Code review: reinstalar por cima de uma instalação manual antiga deixava arquivos
    fora do novo manifesto (ex.: uninstall-manual.sh) e a desinstalação depois falhava."""
    box = Sandbox(tmp_path)
    dpkg_query_stub(box, tmp_path / "nenhum")
    destdir = tmp_path / "destdir"
    lib = destdir / "usr/local/lib/fastpad"
    manifest = destdir / "usr/local/share/fastpad/install-manifest.txt"
    old_files = [lib / "uninstall-manual.sh", lib / "modulo_que_saiu.py"]
    outside = destdir / "usr/local/bin/outro-programa"     # fora do manifesto antigo: intocado
    for path in [*old_files, outside]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("antigo\n", encoding="utf-8")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("".join(f"/{p.relative_to(destdir)}\n" for p in old_files), encoding="utf-8")

    installed = box.run(ROOT / "tools/install-manual.sh", ROOT, DESTDIR=str(destdir))
    assert installed.returncode == 0, installed.stdout + installed.stderr
    for path in old_files:
        assert not path.exists(), path
    assert outside.exists()

    result = box.run(lib / "uninstall.sh", DESTDIR=str(destdir))
    assert result.returncode == 0, result.stdout + result.stderr
    assert not lib.exists()
    box.assert_data_intact()
