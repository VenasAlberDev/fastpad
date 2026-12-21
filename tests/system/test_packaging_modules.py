"""0.10.16: todo módulo de src/ deve ser empacotado/instalado (módulo novo esquecido = app quebrado)."""
import ast
import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
MODULES = sorted(str(p.relative_to(SRC)) for p in SRC.rglob("*.py"))


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


class Packaging(unittest.TestCase):
    # Instalar e registrar cada módulo e ícone de src/ (antes: o nome de cada um procurado no texto de
    # build-deb.sh, install.sh e install-manual.sh). Desde a 1.0.0-beta.2 os scripts usam padrão de nome e o
    # comportamento é conferido rodando-os: tests/system/test_packaging_patterns.py (.deb, instalação manual
    # com DESTDIR, módulo novo sem editar script, install.sh com dpkg --verify) e
    # tests/system/test_deb_build.py::test_cada_modulo_e_icone_de_src_esta_no_pacote.

    # A desinstalação manual limpar a pasta de ícones (antes: texto no uninstall-manual.sh): desde a beta.2
    # o uninstall.sh roda de verdade sobre uma instalação com DESTDIR e a pasta inteira some
    # (tests/system/test_uninstall_preserves_data.py).

    def test_cada_import_local_de_src_existe_como_modulo(self):
        """Todo import do projeto (inclusive dentro de funções e relativo) aponta para algo que existe."""
        local = {m[:-3].replace("/", ".").removesuffix(".__init__") for m in MODULES}
        roots = {name.split(".")[0] for name in local}
        old = {"gamepad_input", "keyboard_mapping", "key_capture", "device_catalog", "device_hotplug",
               "app_identity"}     # nomes de antes da 1.0.0-beta.3
        checked = 0
        for module in MODULES:
            path = SRC / module
            package = list(Path(module).parent.parts)
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    targets = [(alias.name, None) for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    base = package[:len(package) - node.level + 1] if node.level else []
                    prefix = ".".join(base + ([node.module] if node.module else []))
                    targets = [(prefix, alias.name) for alias in node.names]
                else:
                    continue
                for target, attribute in targets:
                    top = target.split(".")[0]
                    self.assertNotIn(top, old, f"{module} importa {target}, movido na 1.0.0-beta.3")
                    if top not in roots:
                        continue
                    checked += 1
                    self.assertIn(target, local, f"{module} importa {target}, que não existe em src/")
                    if attribute and f"{target}.{attribute}" not in local:
                        self.assertTrue(hasattr(importlib.import_module(target), attribute),
                                        f"{module}: {target} não tem {attribute}")
        self.assertGreater(checked, 10)
