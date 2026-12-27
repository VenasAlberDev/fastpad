"""A versão precisa ser a mesma em todo lugar (código, pacote Debian, CHANGELOG, validação).

1.0.0-beta.2: a fonte única é `app_info.APP_VERSION`. O `debian/DEBIAN/control` não tem
mais o campo Version: o `tools/build-deb.sh` o gera a partir dela (conferido no .deb por
tests/system/test_deb_build.py::test_campos_do_controle).
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from app_info import APP_VERSION, NEXT_VERSION  # noqa: E402


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def debian_version(app_version):
    """1.0.0-beta.1 -> 1.0.0~beta.1; versões sem sufixo ficam iguais."""
    return re.sub(r"(\d)b$", r"\1~b", app_version.replace("-", "~", 1))


class Version(unittest.TestCase):
    def test_versao_debian_das_betas(self):
        self.assertEqual(debian_version("1.0.0-beta.1"), "1.0.0~beta.1")
        self.assertEqual(debian_version("1.3.0b"), "1.3.0~b")
        self.assertEqual(debian_version("0.13.2"), "0.13.2")
        self.assertEqual(debian_version("1.0.0"), "1.0.0")

    def test_versao_unica(self):
        app = APP_VERSION
        changelog = re.search(r"^## \[?([0-9][^\s\]]*)", read("CHANGELOG.md"), re.M).group(1)
        # Betas: 1.0.0-beta.N no app, no CHANGELOG e na tag; 1.0.0~beta.N no .deb. Versão final: igual.
        self.assertEqual(app, changelog, "APP_VERSION x primeira entrada do CHANGELOG")
        self.assertRegex(app, r"^\d+\.\d+\.\d+(b|-beta\.\d+)?$")

    def test_versao_em_andamento_nao_fica_atras_da_lancada(self):
        numbers = lambda version: tuple(map(int, version.split("-")[0].rstrip("b").split(".")))  # noqa: E731
        self.assertRegex(NEXT_VERSION, r"^\d+\.\d+\.\d+(-beta\.\d+)?$")
        self.assertGreaterEqual(numbers(NEXT_VERSION), numbers(APP_VERSION), "abrir uma versão muda NEXT_VERSION")

    def test_changelog_mantem_o_historico(self):
        """O histórico não se perde ao mexer no CHANGELOG (regra do CLAUDE.md). Antes (até a beta.13), uma entrada
        por teste de texto (test_source_ui_spacing.py, test_source_scroll_and_hints.py)."""
        versions = set(re.findall(r"^## \[?([0-9][^\s\]]*)", read("CHANGELOG.md"), re.M))
        for version in ("0.5.0", "0.6.0", "0.10.14.6", "0.10.15", "0.11.0", "0.13.2", "1.0.0-beta.1",
                        "1.0.0-beta.12"):
            self.assertIn(version, versions)

    def test_versao_nao_e_escrita_em_outro_lugar(self):
        self.assertNotRegex(read("debian/DEBIAN/control"), r"(?m)^Version:",
                            "o control não pode ter Version: o build-deb.sh a gera de APP_VERSION")
        sources = sorted(p.relative_to(ROOT / "src") for p in (ROOT / "src").rglob("*.py"))
        self.assertIn(Path("app_info.py"), sources)
        for name in sources:
            if name == Path("app_info.py"):
                continue
            self.assertNotRegex(read(f"src/{name}"), r'(?m)^APP_VERSION = "', str(name))

    def test_monitor_e_configurador_usam_a_mesma_versao(self):
        import monitor_main
        self.assertEqual(monitor_main.APP_VERSION, APP_VERSION)
        # o configurador: tests/gui/config/test_config_logging.py (a versão aparece na linha de início do log)
