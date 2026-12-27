"""Uso por programa: de quem é cada processo e as contas (`system.usage.program_rules`)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from system.usage import program_rules as rules  # noqa: E402
from system.usage.program_rules import Process, ProgramUse  # noqa: E402


def tree(**parents):
    """{pid: Process}; `p20=10`: o 20 é filho do 10."""
    return {int(name[1:]): Process(parent, 0, 1, "x") for name, parent in parents.items()}


def test_processo_com_espacos_e_parenteses_no_nome():
    line = "42 (Web (a) b) S 7 42 42 0 -1 0 0 0 0 0 30 12 0 0 20 0 5 0 999 1 1"
    assert rules.parse_process(line) == Process(7, 42, 999, "Web (a) b")
    assert rules.parse_process(line.replace(" S ", " Z ")) is None and rules.parse_process("") is None


def test_cada_processo_e_da_janela_mais_proxima():
    table = tree(p10=1, p11=10, p12=11, p20=12, p21=20, p30=1)
    assert rules.owners(table, {10: "steam", 20: "jogo"}) == {
        10: "steam", 11: "steam", 12: "steam", 20: "jogo", 21: "jogo"}


def test_a_area_de_trabalho_nao_e_de_ninguem():
    """Uma janela do próprio Cinnamon levaria junto tudo o que foi aberto por ele."""
    table = {**tree(p11=10, p12=11), 10: Process(1, 0, 1, "cinnamon")}
    assert rules.owners(table, {10: "cinnamon"}) == {}
    assert rules.owners(table, {10: "cinnamon", 12: "xed"}) == {12: "xed"}


def test_o_fastpad_e_quem_o_abriu_nao_sao_de_ninguem():
    table = tree(p10=1, p11=10, p12=11, p13=10)
    owned = rules.owners(table, {10: "terminal"}, protected={10, 11})
    assert owned == {}


def test_pais_em_circulo_ou_que_sumiram():
    assert rules.owners(tree(p5=6, p6=5, p7=99), {1: "x"}) == {}


def test_tempo_gasto_conta_o_que_nasceu_e_nao_o_numero_reaproveitado():
    before = {1: Process(0, 100, 5), 2: Process(0, 900, 5)}
    after = {1: Process(0, 130, 5), 2: Process(0, 4, 77), 3: Process(0, 6, 80)}
    assert rules.ticks_between(before, after, (1, 2, 3)) == 40


def test_do_mais_pesado_para_o_mais_leve():
    uses = {"a": ProgramUse(1.0, 900), "b": ProgramUse(50.0, 10), "c": ProgramUse(None, None)}
    assert rules.heaviest_first(["d", "c", "a", "b"], uses) == ["b", "a", "d", "c"]
    assert rules.heaviest_first(["d", "c", "a", "b"], uses, by="memory") == ["a", "b", "d", "c"]
    assert rules.heaviest_first(["x", "y"], {"x": ProgramUse(9.0, 9), "y": ProgramUse(1.0, 1, gpu=5.0)}, by="gpu") == ["y", "x"]


def test_programas_que_dividem_um_processo():
    from system.usage.program_rules import window_owners
    assert window_owners([(1, "a"), (2, "b"), (1, "a")]) == ({1: "a", 2: "b"}, {})
    assert window_owners([(1, "writer"), (1, "calc")]) == ({1: "writer"}, {"writer": "writer", "calc": "writer"})
    assert window_owners([(1, "a"), (1, "b"), (2, "b")]) == ({1: "a", 2: "b"}, {"a": "a", "b": "b"})
