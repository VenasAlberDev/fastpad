"""Beta.15 (L3): os logs ficam em inglês, qualquer que seja o idioma da tela (conferido por AST em todo o `src/`).

Todo texto literal dentro de uma chamada de log (`LOG.info(...)`, inclusive os argumentos, como `"on" if x else
"off"`) e de um `print` que não passa por `_()` (a saída que vai para o journal) não pode ter cara de português:
letra acentuada ou palavra que só o português usa. Os textos que a pessoa lê na tela continuam em `_()`.
"""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical", "log"}
ACCENTED = re.compile("[ãõçáéíóúâêôàÃÕÇÁÉÍÓÚÂÊÔÀ]")
PORTUGUESE_WORDS = re.compile(
    r"\b(não|nao|de|da|das|dos|para|com|sem|ao|aos|uma|que|já|ainda|foi|pelo|pela|ou|mas|está|sim|"
    r"abrindo|fechando|controle|aplicativo|janela|tela|arquivo|erro|falha|nenhum|nenhuma|"
    r"ativad[ao]|desativad[ao]|liberad[ao])\b", re.IGNORECASE)


def looks_portuguese(text: str) -> bool:
    return bool(ACCENTED.search(text) or PORTUGUESE_WORDS.search(text))


def _texts(node: ast.AST):
    """Os textos literais dentro de `node`, sem entrar em `_()` (texto traduzido é de tela, não de log)."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_":
        return
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node
        return
    for child in ast.iter_child_nodes(node):
        yield from _texts(child)


def is_log_call(node: ast.Call) -> bool:
    return isinstance(node.func, ast.Attribute) and node.func.attr in LOG_METHODS and bool(node.args)


def is_print(node: ast.Call) -> bool:
    return isinstance(node.func, ast.Name) and node.func.id == "print"


def portuguese_in_logs(source: str, rel: str) -> list[str]:
    problems = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and (is_log_call(node) or is_print(node)):
            for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
                for text in _texts(argument):
                    if looks_portuguese(text.value):
                        problems.append(f"{rel}:{text.lineno}: {text.value!r}")
    return problems


def test_nenhum_log_em_portugues():
    found = [problem for path in sorted(SRC.rglob("*.py"))
             for problem in portuguese_in_logs(path.read_text(encoding="utf-8"), path.relative_to(SRC).as_posix())]
    assert found == [], "\n".join(found)


# --- o verificador ---------------------------------------------------------------------------------------------
def check(code: str) -> list[str]:
    return portuguese_in_logs(textwrap.dedent(code), "x.py")


def test_verificador_acusa_mensagem_argumento_e_print_em_portugues():
    assert check('LOG.info("Controle conectado: %s", node)')
    assert check('LOG.debug("Grab %s", "ativada" if on else "liberada")')
    assert check('LOG.warning("Could not open " "a janela")')
    assert check('print(f"FastPad: não foi possível abrir: {exc}")')
    assert check('self.log.error("Falha ao abrir")')


def test_verificador_aceita_ingles_e_texto_traduzido():
    assert check('LOG.info("Controller connected: %s; opening the Launcher", node)') == []
    assert check('LOG.debug("Grab %s", "on" if on else "released")') == []
    assert check('print(_("Não traduzido aqui: {x}").format(x=1))') == []
    assert check('label.set_text("Configurações")') == []          # fora de log: é a outra regra
