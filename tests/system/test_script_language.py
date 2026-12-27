"""Beta.15 (L1): os scripts de instalação e do pacote falam o idioma do sistema.

Cada script escolhe entre inglês e português pelo primeiro definido de `LANGUAGE`, `LC_ALL`, `LC_MESSAGES` e
`LANG`, como o programa (Python). Os testes rodam os scripts de verdade em cada idioma, com HOME isolado e
dublês no PATH (`sudo`, `apt-get`, `dpkg-query`, `pgrep`, `getent`); nada é instalado: a instalação manual usa
`DESTDIR` e o `install.sh` para na pergunta.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / "debian/usr/lib/fastpad"
ACCENTED = re.compile("[ãçéêíóõúâáàÃÇÉÊÍÓÕÚÂÁÀ]")
LANGUAGES = {"en": dict(LANGUAGE="en_US"), "pt": dict(LANGUAGE="pt_BR")}


def stub(directory: Path, name: str, body: str) -> None:
    path = directory / name
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)


def environment(tmp_path: Path, language: str, **extra) -> dict:
    stubs = tmp_path / "bin"
    stubs.mkdir(exist_ok=True)
    env = {key: value for key, value in os.environ.items()
           if key not in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")}
    env.update(PATH=f"{stubs}:{os.environ['PATH']}", HOME=str(tmp_path), TMPDIR=str(tmp_path),
               PYTHONDONTWRITEBYTECODE="1", **LANGUAGES[language])
    env.update(extra)
    return env


def run(script: Path, *args, env: dict, answer: str = "") -> str:
    result = subprocess.run(["sh", str(script), *map(str, args)], capture_output=True, text=True, env=env,
                            input=answer)
    return result.stdout + result.stderr


def assert_english(output: str) -> None:
    assert not ACCENTED.search(output), output


@pytest.mark.parametrize("variable", ["LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"])
def test_portugues_vem_de_qualquer_variavel_de_idioma(tmp_path, variable):
    env = environment(tmp_path, "en")
    env.pop("LANGUAGE")
    env[variable] = "pt_BR.UTF-8"
    assert "Uso: ./install.sh [--yes]" in run(ROOT / "install.sh", "--bogus", env=env)


def test_a_primeira_variavel_definida_decide(tmp_path):
    env = environment(tmp_path, "en", LANGUAGE="en_US:pt_BR", LANG="pt_BR.UTF-8")
    assert "Usage: ./install.sh [--yes]" in run(ROOT / "install.sh", "--bogus", env=env)


def test_sem_idioma_definido_fala_ingles(tmp_path):
    env = environment(tmp_path, "en")
    env.pop("LANGUAGE")
    assert "Usage: ./install.sh [--yes]" in run(ROOT / "install.sh", "--bogus", env=env)


@pytest.mark.parametrize("language, expected", [
    ("en", ["already installed", "Reinstall with the files from this folder? [Y/n]", "Cancelled: nothing was changed."]),
    ("pt", ["já está instalada", "Reinstalar com os arquivos desta pasta? [S/n]", "Cancelado: nada foi alterado."]),
])
def test_install_sh_pergunta_no_idioma_do_sistema(tmp_path, language, expected):
    version = subprocess.run([str(ROOT / "tools/build-version.sh")], check=True, capture_output=True,
                             text=True).stdout.strip()
    env = environment(tmp_path, language)
    stubs = Path(env["PATH"].split(":")[0])
    stub(stubs, "sudo", "exit 1\n")
    stub(stubs, "apt-get", 'echo "Inst fastpad (1)"\n')
    stub(stubs, "dpkg-query", f"case \"$*\" in *gamepad-launcher*) exit 1 ;; *Status*) printf installed ;; "
                              f"*) printf '%s' '{version.replace('-', '~', 1)}' ;; esac\n")
    output = run(ROOT / "install.sh", env=env, answer="n\n")
    for text in expected:
        assert text in output, output
    if language == "en":
        assert_english(output)


@pytest.mark.parametrize("language, expected", [
    ("en", ["no installation found.", "Final check:"]),
    ("pt", ["nenhuma instalação encontrada.", "Verificação final:"]),
])
def test_uninstall_sh_no_idioma_do_sistema(tmp_path, language, expected):
    env = environment(tmp_path, language, DESTDIR=str(tmp_path / "vazio"))
    stubs = Path(env["PATH"].split(":")[0])
    stub(stubs, "dpkg-query", "exit 1\n")
    stub(stubs, "pgrep", "exit 1\n")
    output = run(ROOT / "uninstall.sh", env=env)
    for text in expected:
        assert text in output, output
    if language == "en":
        assert_english(output)


@pytest.mark.parametrize("language, expected", [
    ("en", ["manual installation on", "files installed in"]),
    ("pt", ["instalação manual em", "arquivos instalados em"]),
])
def test_instalacao_manual_no_idioma_do_sistema(tmp_path, language, expected):
    destdir = tmp_path / "destdir"
    env = environment(tmp_path, language, DESTDIR=str(destdir))
    output = run(ROOT / "tools/install-manual.sh", ROOT, env=env)
    for text in expected:
        assert text in output, output
    if language == "en":
        assert_english(output)


@pytest.mark.parametrize("language, expected", [
    ("en", "no user bus; autostart will try again"),
    ("pt", "sem barramento de usuário; o autostart tentará novamente"),
])
def test_start_service_da_instalacao_manual_no_idioma_do_sistema(tmp_path, language, expected):
    """O `start-service.sh` gerado pela instalação manual também escolhe o idioma ao rodar."""
    if not Path("/run/systemd/system").is_dir():
        pytest.skip("sem systemd: a instalação manual gera o start-service.sh sem mensagens")
    destdir = tmp_path / "destdir"
    subprocess.run(["sh", str(ROOT / "tools/install-manual.sh"), str(ROOT)], check=True, capture_output=True,
                   env=environment(tmp_path, "en", DESTDIR=str(destdir)))
    script = destdir / "usr/local/lib/fastpad/start-service.sh"
    output = run(script, env=environment(tmp_path, language, XDG_RUNTIME_DIR=""))
    assert expected in output, output


def test_instalacao_manual_cria_o_atalho_de_desinstalar_nos_dois_idiomas(tmp_path):
    destdir = tmp_path / "destdir"
    subprocess.run(["sh", str(ROOT / "tools/install-manual.sh"), str(ROOT)], check=True, capture_output=True,
                   env=environment(tmp_path, "en", DESTDIR=str(destdir)))
    entry = (destdir / "usr/local/share/applications/fastpad-uninstall.desktop").read_text(encoding="utf-8")
    assert "Name=Uninstall FastPad\n" in entry
    assert "Name[pt_BR]=Desinstalar FastPad\n" in entry


@pytest.mark.parametrize("language, expected", [("en", "Usage:"), ("pt", "Uso:")])
def test_hook_do_pacote_no_idioma_do_sistema(tmp_path, language, expected):
    env = environment(tmp_path, language)
    stub(Path(env["PATH"].split(":")[0]), "getent", "exit 2\n")
    output = run(HOOKS / "package-session-hook.sh", "acao-desconhecida", env=env)
    assert output.startswith(expected), output


@pytest.mark.parametrize("language, expected", [
    ("en", "could not reach the user's systemd"),
    ("pt", "não foi possível acessar o systemd do usuário"),
])
def test_start_service_do_pacote_no_idioma_do_sistema(tmp_path, language, expected):
    """Sem barramento de usuário (XDG_RUNTIME_DIR vazio e sem DBUS_SESSION_BUS_ADDRESS), o
    `systemctl --user` falha antes de mexer em qualquer serviço."""
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    env = environment(tmp_path, language, XDG_RUNTIME_DIR=str(runtime))
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    output = run(HOOKS / "start-service.sh", env=env)
    assert expected in output, output


@pytest.mark.parametrize("name, translated", [       # o nome no menu é a marca, igual nos dois idiomas
    ("usr/share/applications/fastpad-config.desktop", ("GenericName", "Comment")),
    ("etc/xdg/autostart/fastpad-autostart.desktop", ("Name", "Comment"))])
def test_atalhos_do_pacote_em_ingles_com_traducao(name, translated):
    keys = dict(line.split("=", 1) for line in (ROOT / "debian" / name).read_text(encoding="utf-8").splitlines()
                if "=" in line)
    for key in translated:
        assert_english(keys[key])
        assert keys[f"{key}[pt_BR]"] != keys[key]
