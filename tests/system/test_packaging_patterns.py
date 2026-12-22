"""1.0.0-beta.2: empacotamento sem listas de arquivos.

`tools/build-deb.sh` e `tools/install-manual.sh` instalam todo `.py` de `src/` (com as subpastas do
pacote) e todo arquivo de `src/resources/` por padrão de nome; o `install.sh` confere a instalação com `dpkg --verify` em vez de uma lista. Estes testes
rodam os scripts de verdade (o manual com `DESTDIR` num diretório temporário, o `install.sh` com
dublês de `sudo`, `apt-get`, `dpkg-query` e `dpkg` no PATH) e substituem as asserções de texto que
procuravam cada módulo dentro dos scripts (tests/system/test_packaging_modules.py,
tests/gui/remap/test_controller_drawing.py).

Nada aqui toca o sistema real: com `DESTDIR` o instalador manual não exige root nem mexe em
serviço, caches ou diagnóstico.
"""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
LIB = "/usr/local/lib/fastpad"
MANIFEST = "/usr/local/share/fastpad/install-manifest.txt"


def expected_mode(path: Path) -> int:
    return 0o755 if path.read_bytes()[:2] == b"#!" else 0o644


def sources(root: Path = ROOT) -> list[Path]:
    return sorted(root.glob("src/**/*.py")) + sorted(p for p in root.glob("src/resources/**/*") if p.is_file())


def relative_lib_path(source: Path, root: Path) -> str:
    return str(source.relative_to(root / "src"))


def env_without_bytecode(**extra) -> dict:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.update(extra)
    return env


def install_manual(root: Path, destdir: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(root / "tools/install-manual.sh"), str(root)],
                          capture_output=True, text=True, env=env_without_bytecode(DESTDIR=str(destdir)))


def build_deb(root: Path, output: Path) -> None:
    subprocess.run(["sh", str(root / "tools/build-deb.sh"), str(output)], check=True,
                   capture_output=True, env=env_without_bytecode())


def deb_modes(deb: Path) -> dict[str, int]:
    listing = subprocess.run(["dpkg-deb", "--contents", str(deb)], check=True,
                             capture_output=True, text=True).stdout
    modes = {}
    for line in listing.splitlines():
        perms, path = line.split()[0], line.split()[-1]
        if perms.startswith("-"):
            bits = 0
            for index, char in enumerate(perms[1:10]):
                if char != "-":
                    bits |= 1 << (8 - index)
            modes[path.removeprefix(".")] = bits
    return modes


NEW_MODULES = ("modulo_dividido_m05.py", "subpasta_m09/modulo_novo.py")


def copy_tree_with_new_module(tmp_path: Path) -> Path:
    """Cópia mínima do projeto com módulos (um em subpasta nova) e ícone que nenhum script conhece."""
    root = tmp_path / "projeto"
    for name in ("src", "debian", "tools", "po"):
        shutil.copytree(ROOT / name, root / name, symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("README.md", "uninstall.sh"):
        shutil.copy2(ROOT / name, root / name)
    for name in NEW_MODULES:
        module = root / "src" / name
        module.parent.mkdir(exist_ok=True)
        module.write_text('"""Módulo novo: nenhum script de instalação o menciona."""\n', encoding="utf-8")
    # bytecode da árvore de código-fonte não pode entrar na instalação
    cache = root / "src" / "input" / "__pycache__"
    cache.mkdir()
    (cache / "lixo.py").write_text("", encoding="utf-8")
    icon = root / "src" / "resources" / "icons" / "icone_novo_m05.svg"
    icon.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>\n", encoding="utf-8")
    return root


# --- instalação manual (DESTDIR) -------------------------------------------------------------

@pytest.fixture(scope="module")
def manual(tmp_path_factory) -> Path:
    destdir = tmp_path_factory.mktemp("destdir")
    result = install_manual(ROOT, destdir)
    assert result.returncode == 0, result.stdout + result.stderr
    return destdir


def test_manual_instala_cada_arquivo_de_src_com_o_modo_certo(manual):
    for source in sources():
        installed = manual / LIB.lstrip("/") / relative_lib_path(source, ROOT)
        assert installed.is_file(), installed
        expected = source.read_bytes()
        if source == SRC / "app_info.py":   # a cópia leva a versão com a branch e o commit
            official = re.search(rb'^APP_VERSION = "(.+)"$', expected, re.M).group(1)
            expected = expected.replace(b'APP_VERSION = "' + official, b'APP_VERSION = "' + build_version().encode())
        assert installed.read_bytes() == expected, installed
        assert stat.S_IMODE(installed.stat().st_mode) == expected_mode(source), installed


def test_manual_registra_cada_arquivo_no_manifesto_e_o_manifesto_so_tem_arquivos_instalados(manual):
    entries = (manual / MANIFEST.lstrip("/")).read_text(encoding="utf-8").split()
    for source in sources():
        assert f"{LIB}/{relative_lib_path(source, ROOT)}" in entries, source.name
    assert len(entries) == len(set(entries)), "linha repetida no manifesto"
    for entry in entries:
        assert entry.startswith("/"), entry
        assert (manual / entry.lstrip("/")).is_file(), f"manifesto aponta arquivo não instalado: {entry}"


def translations(root: Path = ROOT) -> list[str]:
    """O caminho de cada tradução compilada dentro da pasta do programa (uma por po/*.po)."""
    return [f"locale/{po.stem}/LC_MESSAGES/fastpad.mo" for po in sorted((root / "po").glob("*.po"))]


def test_manual_instala_e_registra_cada_traducao_compilada(manual):
    """Beta.12: o .mo é gerado na instalação (não fica no git); sem ele o programa abriria em inglês."""
    entries = (manual / MANIFEST.lstrip("/")).read_text(encoding="utf-8").split()
    assert "locale/pt_BR/LC_MESSAGES/fastpad.mo" in translations()
    for name in translations():
        installed = manual / LIB.lstrip("/") / name
        assert installed.read_bytes()[:4] == b"\xde\x12\x04\x95", name      # cabeçalho de um .mo
        assert stat.S_IMODE(installed.stat().st_mode) == 0o644, name
        assert f"{LIB}/{name}" in entries, name


def test_manual_escreve_os_caminhos_finais_e_nao_o_destdir(manual):
    wrapper = (manual / "usr/local/bin/fastpad-monitor").read_text(encoding="utf-8")
    assert f"{LIB}/monitor_main.py" in wrapper
    for entry in (manual / MANIFEST.lstrip("/")).read_text(encoding="utf-8").split():
        assert str(manual) not in entry
    assert str(manual) not in wrapper


# --- pacote Debian ------------------------------------------------------------------------------

def test_deb_instala_cada_arquivo_de_src_com_o_modo_certo(tmp_path):
    deb = tmp_path / "pacote.deb"
    build_deb(ROOT, deb)
    modes = deb_modes(deb)
    for source in sources():
        path = f"/usr/lib/fastpad/{relative_lib_path(source, ROOT)}"
        assert modes.get(path) == expected_mode(source), (path, oct(modes.get(path, 0)))
    for name in translations():
        assert modes.get(f"/usr/lib/fastpad/{name}") == 0o644, name
    assert modes["/usr/bin/fastpad-monitor"] == 0o755
    assert modes["/usr/bin/fastpad-config"] == 0o755


def test_modulo_e_icone_novos_entram_sem_editar_script(tmp_path):
    """Dividir um módulo não exige editar nenhum script."""
    root = copy_tree_with_new_module(tmp_path)
    deb = tmp_path / "pacote.deb"
    build_deb(root, deb)
    modes = deb_modes(deb)
    for name in NEW_MODULES:
        assert modes.get(f"/usr/lib/fastpad/{name}") == 0o644, name
    assert not [path for path in modes if "__pycache__" in path]
    assert modes.get("/usr/lib/fastpad/resources/icons/icone_novo_m05.svg") == 0o644

    destdir = tmp_path / "destdir"
    result = install_manual(root, destdir)
    assert result.returncode == 0, result.stdout + result.stderr
    entries = (destdir / MANIFEST.lstrip("/")).read_text(encoding="utf-8").split()
    assert not [entry for entry in entries if "__pycache__" in entry]
    for name in (*NEW_MODULES, "resources/icons/icone_novo_m05.svg"):
        assert (destdir / LIB.lstrip("/") / name).is_file(), name
        assert f"{LIB}/{name}" in entries, name


def test_build_deb_recusa_control_com_version_escrita(tmp_path):
    root = copy_tree_with_new_module(tmp_path)
    control = root / "debian/DEBIAN/control"
    control.write_text(control.read_text(encoding="utf-8").replace(
        "Package: fastpad\n", "Package: fastpad\nVersion: 9.9.9\n"), encoding="utf-8")
    result = subprocess.run(["sh", str(root / "tools/build-deb.sh"), str(tmp_path / "x.deb")],
                            capture_output=True, text=True, env=env_without_bytecode())
    assert result.returncode != 0
    assert "Version" in result.stderr
    assert not (tmp_path / "x.deb").exists()


# --- install.sh: conferência pelo dpkg ------------------------------------------------------------

def write_stub(directory: Path, name: str, body: str) -> None:
    path = directory / name
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)


def build_version() -> str:
    """A versão da instalação feita desta árvore."""
    return subprocess.run([str(ROOT / "tools/build-version.sh")], check=True, capture_output=True,
                          text=True).stdout.strip()


def debian_build_version() -> str:
    return build_version().replace("-", "~", 1)


def test_install_sh_falha_quando_o_dpkg_aponta_arquivo_ausente(tmp_path):
    """Sem lista própria, o install.sh confia no `dpkg --verify` e para diante de arquivo ausente."""
    stubs = tmp_path / "bin"
    stubs.mkdir()
    calls = tmp_path / "calls.log"
    version = debian_build_version()
    write_stub(stubs, "sudo", f'echo "sudo $*" >> "{calls}"\nexec "$@"\n')
    write_stub(stubs, "apt-get", f'echo "apt-get $*" >> "{calls}"\nexit 0\n')
    write_stub(stubs, "dpkg-query", f'''echo "dpkg-query $*" >> "{calls}"
case "$*" in
    *gamepad-launcher*) exit 1 ;;
    *Status*) printf installed ;;
    *Version*) printf '%s' '{version}' ;;
    *) exit 1 ;;
esac
''')
    write_stub(stubs, "dpkg", f'''echo "dpkg $*" >> "{calls}"
[ "$1" = --verify ] && [ "$2" = fastpad ] || exit 2
echo "dpkg: aviso: problema ao ler o registro de outro pacote" >&2
echo "missing     /usr/lib/fastpad/modulo_dividido_m05.py"
''')
    env = env_without_bytecode(PATH=f"{stubs}:{os.environ['PATH']}", TMPDIR=str(tmp_path), HOME=str(tmp_path))
    result = subprocess.run(["sh", str(ROOT / "install.sh")], capture_output=True, text=True, env=env, input="s\n")
    log = calls.read_text(encoding="utf-8")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "apt-get install" in log
    assert "dpkg --verify fastpad" in log
    assert "modulo_dividido_m05.py" in result.stderr
    # Code review: só a saída padrão do dpkg conta como arquivo com problema; um aviso
    # no stderr (de outro pacote, por exemplo) não pode virar "arquivo ausente".
    assert "outro pacote" not in result.stderr.split("ausentes ou alterados", 1)[-1]
    assert "--check" not in result.stdout + result.stderr   # parou antes do diagnóstico


def run_install_sh(tmp_path, installed: str, answer: str, *args: str, extra: str = "", old: str = "",
                   destdir: Path | None = None):
    """Roda o install.sh com a versão `installed` do fastpad e a `old` do gamepad-launcher (o nome de antes)
    simuladas; o `sudo` falso falha, e nada é instalado. A simulação do APT (-s) fica em `calls.log.simulation`."""
    stubs = tmp_path / "bin"
    stubs.mkdir()
    calls = tmp_path / "calls.log"
    calls.touch()
    current = debian_build_version() if installed == "igual" else installed
    write_stub(stubs, "sudo", f'echo "sudo $*" >> "{calls}"\necho "erro simulado do APT"\nexit 1\n')
    write_stub(stubs, "apt-get", f'echo "apt-get $*" >> "{calls}.simulation"\necho "Inst fastpad (1)"\n{extra}\n')
    write_stub(stubs, "dpkg-query", f'''case "$*" in *gamepad-launcher*) version='{old}' ;; *) version='{current}' ;; esac
[ -n "$version" ] || exit 1
case "$*" in *Status*) printf installed ;; *) printf '%s' "$version" ;; esac
''')
    env = env_without_bytecode(PATH=f"{stubs}:{os.environ['PATH']}", TMPDIR=str(tmp_path), HOME=str(tmp_path))
    if destdir is not None:
        env["DESTDIR"] = str(destdir)
    result = subprocess.run(["sh", str(ROOT / "install.sh"), *args], capture_output=True, text=True, env=env,
                            input=answer)
    return result, calls.read_text(encoding="utf-8")


@pytest.mark.parametrize("installed, answer, message, option", [
    ("igual", "\n", "já está instalada", "--reinstall"),
    ("99.0.0", "s\n", "versão superior (99.0.0)", "--allow-downgrades"),
    ("0.1.0", "", "atualizando da versão 0.1.0", None),
    ("", "", "instalando a versão", None),
])
def test_install_sh_avisa_a_versao_ja_instalada(tmp_path, installed, answer, message, option):
    """Beta.7: com a mesma versão, o APT não trocava nada e o script dizia "instalação concluída"."""
    result, log = run_install_sh(tmp_path, installed, answer)
    assert result.returncode == 1, result.stdout + result.stderr
    assert message in result.stdout
    assert "apt-get install -y --no-remove" in log
    for name in ("--reinstall", "--allow-downgrades"):
        assert (name in log) is (name == option)
    # saída enxuta: os detalhes ficam no log e só aparecem quando a etapa falha
    assert "Pacote criado" not in result.stdout
    assert "erro simulado do APT" in result.stderr
    assert "Pacote criado" in (tmp_path / ".local/state/fastpad/install.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("installed, answer, code", [
    ("igual", "n\n", 0), ("99.0.0", "\n", 0), ("99.0.0", "n\n", 0), ("igual", "", 1),
])
def test_install_sh_sem_confirmacao_nao_instala(tmp_path, installed, answer, code):
    result, log = run_install_sh(tmp_path, installed, answer)
    assert result.returncode == code, result.stdout + result.stderr
    assert log == ""


def test_install_sh_yes_nao_pergunta(tmp_path):
    result, log = run_install_sh(tmp_path, "igual", "", "--yes")
    assert "[S/n]" not in result.stdout
    assert "--reinstall" in log


def test_install_sh_pergunta_antes_de_instalar_outros_pacotes(tmp_path):
    result, log = run_install_sh(tmp_path, "", "n\n", extra='echo "Inst python3-evdev (1)"')
    assert "python3-evdev" in result.stdout
    assert result.returncode == 0 and log == ""


# --- install.sh: troca do Gamepad Launcher (o nome de antes da 1.0.0) -------------------------------

def simulation(tmp_path) -> str:
    path = tmp_path / "calls.log.simulation"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def test_install_sh_tira_o_pacote_antigo_na_mesma_operacao(tmp_path):
    result, log = run_install_sh(tmp_path, "", "\n", old="1.0.0")
    assert result.returncode == 1, result.stdout + result.stderr             # o sudo falso falha
    assert "gamepad-launcher será removido" in result.stdout
    assert "[S/n]" in result.stdout
    [simulated] = simulation(tmp_path).splitlines()
    assert simulated.startswith("apt-get -s install ") and simulated.endswith(" gamepad-launcher-")
    assert "--no-remove" not in simulated
    [installed] = [line for line in log.splitlines() if "apt-get install" in line]
    assert installed.endswith(" gamepad-launcher-") and "--no-remove" not in installed
    assert "purge" not in log


def test_install_sh_sem_o_pacote_antigo_nao_remove_nada(tmp_path):
    result, log = run_install_sh(tmp_path, "", "")
    assert "--no-remove" in simulation(tmp_path)
    assert "gamepad-launcher" not in simulation(tmp_path) + log


def test_install_sh_recusa_trocar_quando_o_apt_removeria_outro_pacote(tmp_path):
    result, log = run_install_sh(tmp_path, "", "\n", old="1.0.0",
                                 extra='echo "Remv gamepad-launcher [1.0.0]"\necho "Remv outro-pacote [2]"')
    assert result.returncode == 1
    assert "outro-pacote" in result.stderr
    assert log == ""


def test_install_sh_sem_confirmacao_mantem_o_pacote_antigo(tmp_path):
    result, log = run_install_sh(tmp_path, "", "n\n", old="1.0.0")
    assert result.returncode == 0, result.stdout + result.stderr
    assert log == "" and simulation(tmp_path) == ""


@pytest.mark.parametrize("old", ["1.0.0~beta.1", "0.13.2"])
def test_install_sh_recusa_trocar_pacote_antigo_que_apagaria_os_dados(tmp_path, old):
    """Code review da 1.0.0~beta.2: até a 1.0.0~beta.1 o prerm do pacote apagava os dados, e o APT o roda ao tirá-lo."""
    result, log = run_install_sh(tmp_path, "", "\n", old=old)
    assert result.returncode == 1
    assert "apagaria seus dados" in result.stderr
    assert log == "" and simulation(tmp_path) == ""


def old_manual_installation(tmp_path, uninstaller_body: str) -> Path:
    destdir = tmp_path / "destdir"
    (destdir / "usr/local/share/gamepad-launcher").mkdir(parents=True)
    (destdir / "usr/local/share/gamepad-launcher/install-manifest.txt").write_text("/usr/local/bin/x\n")
    uninstaller = destdir / "usr/local/lib/gamepad-launcher/uninstall.sh"
    uninstaller.parent.mkdir(parents=True)
    uninstaller.write_text("#!/bin/sh\n" + uninstaller_body, encoding="utf-8")
    return destdir


def test_install_sh_tira_a_instalacao_manual_antiga_pelo_desinstalador_dela(tmp_path):
    destdir = old_manual_installation(tmp_path, f'echo "uninstall.sh antigo" >> "{tmp_path}/calls.log"\n')
    result, log = run_install_sh(tmp_path, "", "\n", destdir=destdir)
    assert "instalação manual dele em /usr/local será removida" in result.stdout
    assert log.splitlines()[0] == "uninstall.sh antigo"                    # antes de instalar o novo
    assert "apt-get install" in log


def test_install_sh_para_se_a_instalacao_manual_antiga_nao_sai(tmp_path):
    destdir = old_manual_installation(tmp_path, "exit 1\n")
    result, log = run_install_sh(tmp_path, "", "\n", destdir=destdir)
    assert result.returncode == 1
    assert "Nada foi instalado" in result.stderr
    assert log == "" and simulation(tmp_path) == ""
