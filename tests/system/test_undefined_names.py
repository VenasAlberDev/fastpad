"""Todo nome global usado em `src/` existe no módulo: um `import` esquecido ao dividir um arquivo só
apareceria quando o usuário chegasse naquele trecho. Também aponta o `import` que sobrou sem uso."""
from __future__ import annotations

import ast
import builtins
import symtable
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"
FILES = sorted(SRC.rglob("*.py"))
IMPLICIT = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__package__", "__class__"}


def undefined_names(source: str) -> set[str]:
    top = symtable.symtable(source, "módulo", "exec")
    defined = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    used, pending = set(), [top]
    while pending:
        table = pending.pop()
        pending += table.get_children()
        for symbol in table.get_symbols():
            if symbol.is_global() and symbol.is_assigned():
                defined.add(symbol.get_name())
            if symbol.is_referenced() and (table is top or symbol.is_global()):
                used.add(symbol.get_name())
    return used - defined - IMPLICIT


def unused_imports(source: str) -> set[str]:
    tree = ast.parse(source)
    imported = {(alias.asname or alias.name).split(".")[0]
                for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                if getattr(node, "module", "") != "__future__" for alias in node.names}
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    exported = {item.value for node in tree.body if isinstance(node, ast.Assign)
                and any(getattr(t, "id", "") == "__all__" for t in node.targets) for item in node.value.elts}
    return imported - used - exported


def test_o_verificador_funciona():
    assert undefined_names("import os\ndef f(a):\n    return os.path.join(a, faltou)\n") == {"faltou"}
    assert undefined_names("def f():\n    global x\n    x = 1\n    return [y for y in (x, __file__)]\n") == set()
    assert unused_imports("import os\nfrom a import b as c, d\nprint(d)\n") == {"os", "c"}


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(SRC)))
def test_nomes_usados_existem(path):
    assert undefined_names(path.read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(SRC)))
def test_nao_sobra_import_sem_uso(path):
    if path.name == "__init__.py":
        return
    assert unused_imports(path.read_text(encoding="utf-8")) == set()
