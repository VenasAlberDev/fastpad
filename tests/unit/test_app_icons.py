"""Busca do ícone de um aplicativo, comum ao Launcher e ao configurador, com cache."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from system.app_icons import AppIconFinder  # noqa: E402


class Icon:
    def __init__(self, *names):
        self.names = list(names)

    def get_names(self):
        return list(self.names)


STEAM, HEROIC, OTHER = Icon("steam"), Icon("com.heroic", "heroic"), Icon("other")
PROGRAMS = [
    ("Outro Steam", "/usr/bin/other", OTHER),
    ("Steam", "/usr/bin/steam", STEAM),
    ("Heroic Games Launcher", "/opt/Heroic/heroic --flag", HEROIC),
]


def finder(programs=PROGRAMS):
    reads = []

    def read():
        reads.append(1)
        return iter(programs)

    return AppIconFinder(read), reads


def test_executable_wins_over_partial_name():
    icon, names = finder()[0].find("Steam (Big Picture)", "steam steam://open/bigpicture")
    assert icon is STEAM
    assert names == ("steam", "steam (big picture)", "steam-(big-picture)")


def test_partial_name_is_enough_and_names_do_not_repeat():
    icon, names = finder()[0].find("Heroic", "flatpak run com.heroic")
    assert icon is HEROIC
    assert names == ("com.heroic", "heroic", "flatpak")


def test_unknown_app_still_gets_conventional_names():
    icon, names = finder()[0].find("Meu Jogo", "/opt/Jogo/Run.sh")
    assert icon is None
    assert names == ("run.sh", "meu jogo", "meu-jogo")


def test_first_program_wins_a_tie_and_programs_without_icon_are_skipped():
    first, second = Icon("a"), Icon("b")
    search, _ = finder([("App", "app", None), ("App", "app", first), ("App", "app", second)])
    assert search.find("App", "app")[0] is first


def test_programs_are_read_once_until_cleared():
    programs = list(PROGRAMS)
    search, reads = finder(programs)
    assert reads == []
    search.find("Steam", "steam")
    search.find("Heroic", "heroic")
    assert search.find("Novo", "novo")[0] is None
    assert len(reads) == 1
    new = Icon("novo")
    programs.append(("Novo", "novo", new))
    search.clear()
    assert search.find("Novo", "novo")[0] is new
    assert len(reads) == 2


def test_failure_in_the_middle_keeps_what_was_read():
    def read():
        yield from PROGRAMS
        raise RuntimeError("metadados quebrados")

    assert AppIconFinder(read).find("Steam", "steam")[0] is STEAM


def test_unbalanced_quotes_in_the_command_do_not_fail():
    assert finder()[0].find("X", "'quebrado")[1][0] == "'quebrado"


def test_env_before_the_program_does_not_match_other_programs_that_use_env():
    """Um jogo com pasta própria vira `env --chdir=... jogo`; o atalho do Wine também começa com `env`."""
    wine, game = Icon("wine"), Icon("jogo")
    search, _reads = finder([("Editor do Wine", "env", wine), ("Meu Jogo", "/opt/jogo/run", game)])
    assert search.find("Meu Jogo", "env --chdir=/opt/jogo /opt/jogo/run")[0] is game
    assert search.find("Outro nome", "env A=1 /opt/jogo/run")[0] is game


def test_nome_de_quem_divide_o_executavel_com_outros():
    office = [(f"LibreOffice {name}", "libreoffice", None, f"libreoffice-{name.lower()}", f"libreoffice-{name.lower()}")
              for name in ("Calc", "Writer")]
    found = finder([*office, ("Planilhas", "sheets", None, "org.sheets", "Sheets-App"), *PROGRAMS])[0]
    assert found.name_of("libreoffice-writer", "libreoffice") == "LibreOffice Writer"
    assert found.name_of("libreoffice-startcenter", "libreoffice") is None, "não se sabe qual: melhor nenhum do que o errado"
    assert found.name_of("sheets-app") == "Planilhas"
    assert found.name_of("desconhecido", "other") == "Outro Steam"
