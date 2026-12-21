"""Quais launchers conhecidos estão instalados (sistema, Flatpak e AppImage do ES-DE)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))   # o HOME já vem isolado pelo conftest
from launcher.rules import build_launch_argv  # noqa: E402
from system import installed_launchers as launchers  # noqa: E402


@pytest.fixture
def machine(tmp_path):
    """Computador de mentira: (instalar no sistema, instalar em Flatpak, guardar AppImage, procurar)."""
    folders = {name: tmp_path / name for name in ("bin", "flatpak", "Meus Apps")}
    for folder in folders.values():
        folder.mkdir()

    def executable(folder, name, mode=0o755):
        file = folders[folder] / name
        file.write_text("")
        file.chmod(mode)
        return str(file)

    def flatpak(identifier):
        (folders["flatpak"] / identifier / "current").mkdir(parents=True)

    def search():
        return launchers.installed_launchers(
            path=str(folders["bin"]), flatpaks=[folders["flatpak"], tmp_path / "nada"],
            appimages=[tmp_path / "nada", folders["Meus Apps"]])
    return executable, flatpak, search


def test_nada_instalado(machine):
    assert machine[2]() == []


def test_do_sistema_com_o_caminho_e_os_argumentos(machine):
    executable, _flatpak, search = machine
    steam = executable("bin", "steam")
    executable("bin", "outro-programa")
    assert search() == [{"name": "Steam", "command": steam, "arguments": "-bigpicture"}]


def test_cada_launcher_conhecido_e_achado_nas_duas_formas(machine):
    executable, flatpak, search = machine
    for _name, program, _arguments, identifier in launchers.KNOWN:
        executable("bin", program)
        flatpak(identifier)
    names = [item["name"] for item in search()]
    assert names == [label for name, *_ in launchers.KNOWN for label in (name, f"{name} (Flatpak)")]


def test_so_em_flatpak_fica_com_o_nome_simples_e_o_comando_inicia(machine):
    _executable, flatpak, search = machine
    flatpak("org.libretro.RetroArch")
    (found,) = search()
    assert found["name"] == "RetroArch"
    assert build_launch_argv(found["command"], found["arguments"]) == ["flatpak", "run", "org.libretro.RetroArch"]


def test_flatpak_removido_que_deixou_a_pasta_nao_conta(machine, tmp_path):
    (tmp_path / "flatpak" / "net.lutris.Lutris").mkdir()
    assert machine[2]() == []


def test_appimage_do_es_de_em_pasta_com_espaco(machine):
    executable, _flatpak, search = machine
    file = executable("Meus Apps", "ES-DE_x64.AppImage")
    executable("Meus Apps", "Outro.AppImage")
    (found,) = search()
    assert found["name"] == "ES-DE"
    assert build_launch_argv(found["command"]) == [file]


def test_appimage_sem_permissao_de_execucao_nao_aparece(machine):
    machine[0]("Meus Apps", "ES-DE_x64.AppImage", mode=0o644)
    assert machine[2]() == []


@pytest.mark.parametrize("command, program", [
    ("/usr/bin/steam", "steam"), ("steam", "steam"), ("'/a b/ES-DE.AppImage'", "es-de.appimage"),
    ("flatpak run net.lutris.Lutris", "net.lutris.lutris"),
    ("/usr/bin/flatpak run --branch=stable net.lutris.Lutris -d", "net.lutris.lutris"),
    ("", ""), ("'aspas abertas", ""),
])
def test_identidade_do_programa(command, program):
    assert launchers.program_of(command) == program
