"""As bibliotecas que o programa abre por `ctypes`, uma por linha: nada as liga ao programa, então o `ldd` não as vê.

Uso, no assemble.sh: `python3 opened_libraries.py PASTA_DO_PROGRAMA`. Lê, nos módulos que chamam `CDLL` ou `find_library`, o
nome passado na chamada, os de uma lista percorrida por ela (`for name in ("X11", "Xtst")`) e os textos `libfoo.so.N`.
Um módulo em que não acha nenhum nome é erro: a biblioteca dele faltaria no pacote sem ninguém saber.
"""
import ast
import re
import sys
from pathlib import Path

LOADERS = ("CDLL", "find_library")
FILE_NAME = re.compile(r"lib[\w.+-]+\.so(\.\d+)*")


def _loads(node):
    return isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in LOADERS


def _texts(nodes):
    return {node.value for top in nodes for node in ast.walk(top)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def opened_by(source):
    """Os nomes de arquivo (`libfoo.so` ou `libfoo.so.N`) que um módulo abre; None se ele não abre nenhuma."""
    tree = ast.parse(source)
    calls = [node for node in ast.walk(tree) if _loads(node)]
    if all(call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value is None for call in calls):
        return None                 # nada, ou só `CDLL(None)`: o próprio processo
    names = {text for text in _texts([tree]) if FILE_NAME.fullmatch(text)}
    names |= _texts(argument for call in calls for argument in call.args[:1])
    for node in ast.walk(tree):
        if isinstance(node, (ast.ListComp, ast.GeneratorExp)) and _loads(node.elt):
            names |= _texts(generator.iter for generator in node.generators)
    return {name if FILE_NAME.fullmatch(name) else f"lib{name}.so" for name in names}


def opened_in(folder):
    found = set()
    for path in sorted(Path(folder).rglob("*.py")):
        names = opened_by(path.read_text(encoding="utf-8"))
        if names is not None and not names:
            raise SystemExit(f"Erro: {path} abre uma biblioteca por ctypes e o nome dela não foi achado.")
        found |= names or set()
    return found


if __name__ == "__main__":
    print("\n".join(sorted(opened_in(sys.argv[1]))))
