"""O .deb temporário que o tests-validate.sh gerava, agora como teste de comportamento.

Mesmas verificações de antes (Package, Version, Installed-Size, conteúdo, `--version`), com a
versão lida de `tools/build-version.sh` e as listas tiradas de `src/` em vez de escritas à mão: módulo ou
ícone novo entra sozinho na conferência. Substitui as asserções de texto que procuravam essas
verificações dentro do tests-validate.sh (1.0.0-beta.1).

Beta.13: um pacote só para todos os testes de pacote (antes, test_deb_dependencies.py e test_readme_deb.py
geravam o deles); dependências, README e executáveis vieram para cá.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
APP_VERSION = re.search(r'^APP_VERSION = "([^"]+)"',
                        (SRC / "app_info.py").read_text(encoding="utf-8"), re.M).group(1)
BUILD_VERSION = subprocess.run([str(ROOT / "tools/build-version.sh")], check=True, capture_output=True,
                               text=True).stdout.strip()
LIB = "/usr/lib/fastpad"
MODULES = sorted(str(p.relative_to(SRC)) for p in SRC.rglob("*.py"))
RESOURCES = sorted(str(p.relative_to(SRC)) for p in (SRC / "resources").rglob("*") if p.is_file())


@pytest.fixture(scope="module")
def deb(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("deb") / "fastpad.deb"
    subprocess.run([str(ROOT / "tools/build-deb.sh"), str(path)], check=True, capture_output=True)
    return path


def field(deb: Path, name: str) -> str:
    return subprocess.run(["dpkg-deb", "-f", str(deb), name], check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture(scope="module")
def contents(deb) -> str:
    return subprocess.run(["dpkg-deb", "--contents", str(deb)], check=True,
                          capture_output=True, text=True).stdout


def test_campos_do_controle(deb):
    assert field(deb, "Package") == "fastpad"
    assert field(deb, "Version") == BUILD_VERSION.replace("-", "~", 1)   # 1.0.0-beta.1 -> 1.0.0~beta.1
    assert int(field(deb, "Installed-Size")) > 0


def test_substitui_o_pacote_do_nome_antigo(deb):
    """1.0.0: o Gamepad Launcher passou a se chamar FastPad. O APT tira o pacote antigo ao instalar o novo."""
    assert depends(deb, "Conflicts") == ["gamepad-launcher"]
    assert depends(deb, "Replaces") == ["gamepad-launcher"]


def test_nenhum_arquivo_do_pacote_tem_o_nome_antigo(contents, extracted):
    """Nem no caminho nem no conteúdo dos arquivos instalados: o nome antigo só fica no controle (Conflicts/Replaces)
    e, no código, na pasta de dados de onde a migração copia (`paths.legacy_config_dir`)."""
    old = re.compile(r"gamepad[-_ ]launcher|controller-launcher|GAMEPAD_LAUNCHER", re.I)
    assert not old.search(contents)
    allowed = {Path(LIB.lstrip("/")) / "paths.py"}
    found = [str(path.relative_to(extracted)) for path in extracted.rglob("*")
             if path.is_file() and path.relative_to(extracted) not in allowed
             and old.search(path.read_bytes().decode("utf-8", "replace"))]
    assert found == []
    assert (extracted / LIB.lstrip("/") / "locale/pt_BR/LC_MESSAGES/fastpad.mo").is_file()


def depends(deb: Path, name: str) -> list[str]:
    return [re.split(r"\s|\(", item.strip(), maxsplit=1)[0] for item in field(deb, name).split(",") if item.strip()]


@pytest.fixture(scope="module")
def extracted(deb, tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("raiz")
    subprocess.run(["dpkg-deb", "-x", str(deb), str(root)], check=True)
    return root


def test_depends_e_recommends(deb):
    """`python3-cairo` e `python3-dbus` são obrigatórios; janelas, teclado virtual, menu do Mint, `bluez`
    (computadores sem Bluetooth instalam normalmente) e a biblioteca de som são opcionais: `Recommends`."""
    for name in ("python3", "python3-gi", "gir1.2-gtk-3.0", "python3-evdev", "python3-pyudev",
                 "systemd", "udev", "procps", "python3-cairo", "python3-gi-cairo", "python3-dbus", "libxtst6",
                 "gir1.2-lightdm-1"):
        assert name in depends(deb, "Depends"), name
    assert sorted(depends(deb, "Recommends")) == sorted(["xdotool", "wmctrl", "x11-utils", "onboard", "bluez",
                                                               "gir1.2-cmenu-3.0", "libcanberra0t64", "libxcb-res0"])
    field = subprocess.run(["dpkg-deb", "-f", str(deb), "Recommends"], capture_output=True, text=True, check=True).stdout
    assert "libcanberra0t64 | libcanberra0" in field, "nome novo no Ubuntu 24.04 e no Mint 22; o antigo, antes deles"


def test_modulos_de_terceiros_que_os_programas_carregam_estao_no_depends(deb):
    """Substitui a busca de `import cairo` no código: importa as telas e o monitor e confere, pelo dpkg, o pacote
    de cada módulo de fora carregado."""
    code = ("import sys; before = set(sys.modules); import monitor_main as m; m.initialize_runtime_dependencies(); "
            "import config_main, launcher.monitor, ui.launcher.window, ui.config.window, ui.drawing.gamepad; "
            "print('\\n'.join(sorted({getattr(sys.modules[n], '__file__', None) or '' for n in set(sys.modules) - before})))")
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    out = subprocess.run([sys.executable, "-c", code], cwd=SRC, env=dict(env, PYTHONPATH=str(SRC)),
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    files = [f for f in out.stdout.splitlines() if f.startswith("/usr/lib/python3/")]
    assert any("/cairo/" in f for f in files) and any("/evdev/" in f for f in files), files
    owners = subprocess.run(["dpkg", "-S", *files], capture_output=True, text=True).stdout
    packages = {line.split(":")[0] for line in owners.splitlines() if ":" in line}
    assert packages and packages <= set(depends(deb, "Depends")), packages - set(depends(deb, "Depends"))


def test_readme_do_pacote_e_o_da_raiz(extracted):
    packaged = extracted / "usr/share/doc/fastpad/README.md"
    assert packaged.read_bytes() == (ROOT / "README.md").read_bytes()


def test_executaveis_de_usr_bin_tem_modo_0755(contents):
    """Substitui a busca do `chmod 0755` no build-deb.sh (test_source_debian_entry_points.py)."""
    for program in ("fastpad-monitor", "fastpad-config"):
        line = next(l for l in contents.splitlines() if l.endswith(f"./usr/bin/{program}"))
        assert line.startswith("-rwxr-xr-x "), line


def test_regra_udev_do_teclado_da_acesso_ao_usuario_da_sessao(extracted):
    """O atalho global do teclado lê /dev/input; sem `uaccess` o usuário não tem permissão (0.10.13)."""
    rule = (extracted / "etc/udev/rules.d/70-fastpad-keyboard.rules").read_text(encoding="utf-8")
    assert re.search(r'ID_INPUT_KEYBOARD.*TAG\+="uaccess"', rule), rule


def test_listas_tiradas_de_src_nao_estao_vazias():
    for name in ("monitor_main.py", "config_main.py", "system/desktop/cinnamon.py",
                 "app_info.py", "paths.py",
                 "logging_setup.py", "input/gamepad.py",
                 "input/keyboard.py", "input/mode.py", "devices/catalog.py",
                 "devices/hotplug.py", "devices/key_reader.py",
                 "ui/common/app_identity.py"):
        assert name in MODULES
    assert "resources/icons/controle_xbox.svg" in RESOURCES
    assert "resources/themes/default/launcher.css" in RESOURCES
    assert "resources/themes/default/config.css" in RESOURCES


def test_cada_modulo_e_recurso_de_src_esta_no_pacote(contents):
    for module in MODULES:
        assert f"{LIB}/{module}" in contents, module
    for resource in RESOURCES:
        assert f"{LIB}/{resource}" in contents, resource


def test_pontos_de_entrada_e_servico_estao_no_pacote(contents):
    for item in ("/usr/bin/fastpad-monitor", f"{LIB}/start-service.sh",
                 "/usr/lib/systemd/user/fastpad.service"):
        assert item in contents, item


def test_programas_extraidos_do_pacote_carregam_so_com_os_arquivos_dele(deb, tmp_path):
    """Extrai o .deb e importa os dois programas com o `src/` fora do caminho: módulo ou `__init__`
    esquecido no pacote aparece aqui, não só na instalação do usuário."""
    subprocess.run(["dpkg-deb", "-x", str(deb), str(tmp_path / "raiz")], check=True)
    lib = tmp_path / "raiz" / LIB.lstrip("/")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for program, option in (("monitor_main.py", "--version"), ("config_main.py", "--help")):
        result = subprocess.run([sys.executable, str(lib / program), option],
                                capture_output=True, text=True, env=env, cwd=tmp_path)
        assert result.returncode == 0, result.stdout + result.stderr
    code = ("import paths as p; "
            "assert (p.icons_dir() / 'controle_xbox.svg').is_file(), p.icons_dir(); "
            "assert (p.themes_dir() / 'default/launcher.css').is_file(), p.themes_dir(); print(p.APP_ROOT)")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            env=dict(env, PYTHONPATH=str(lib)), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == str(lib.resolve())


def test_programa_extraido_do_pacote_fala_portugues_com_o_sistema_em_portugues(deb, tmp_path):
    """Beta.12: o .mo vai no pacote, ao lado do código, e o i18n o acha sem configuração (sem a pasta da sessão de
    testes); com outro idioma, o texto do código (inglês)."""
    subprocess.run(["dpkg-deb", "-x", str(deb), str(tmp_path / "raiz")], check=True)
    lib = tmp_path / "raiz" / LIB.lstrip("/")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "FASTPAD_LOCALE_DIR")}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(lib))
    code = ('import i18n; from input import keyboard; '
            'print("Language: pt_BR" in i18n._(""), keyboard.action_label("confirm"))')   # _("") é o cabeçalho
    for language, expected in (("pt_BR", "True Confirmar"), ("pt_BR:pt:en", "True Confirmar"),
                               ("en", "False Confirm"), ("de_DE", "False Confirm")):
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=tmp_path,
                                env=dict(env, LANGUAGE=language))
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == expected, language


def test_version_do_codigo_fonte():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    out = subprocess.run([sys.executable, str(SRC / "monitor_main.py"), "--version"],
                         check=True, capture_output=True, text=True, env=env).stdout
    assert APP_VERSION in out


def test_checkout_com_umask_0002_gera_o_mesmo_modo(tmp_path):
    """Beta.14: num checkout com umask 0002 (arquivos 0664/0775) o .deb não era montado; e o pacote não pode levar
    arquivo gravável pelo grupo."""
    copy = tmp_path / "checkout"
    for name in ("src", "debian", "po", "tools"):
        shutil.copytree(ROOT / name, copy / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "README.md", copy / "README.md")
    for path in [copy, *copy.rglob("*")]:
        path.chmod(path.stat().st_mode | 0o020)
    output = tmp_path / "pacote.deb"
    subprocess.run(["sh", "-c", 'umask 0002 && exec "$0" "$1"', str(copy / "tools/build-deb.sh"), str(output)],
                   check=True, capture_output=True)
    listing = subprocess.run(["dpkg-deb", "--contents", str(output)], check=True,
                             capture_output=True, text=True).stdout.splitlines()
    assert [line for line in listing if line[5] == "w"] == []
    helper = next(line for line in listing if line.endswith("/start-service.sh"))
    assert helper.startswith("-rwxr-xr-x")
