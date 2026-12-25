"""O limite de CPU dos testes: o que está livre menos 10%."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("run_limited", Path(__file__).parents[2] / "tools/run-limited.py")
run_limited = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_limited)


@pytest.mark.parametrize("free, allowed", [(100, 90), (40, 30), (10, 0), (3, 0)])
def test_usa_o_que_esta_livre_menos_dez_por_cento(free, allowed):
    assert run_limited.allowance(free) == allowed


def test_o_limite_e_contado_por_nucleo_e_nunca_e_zero(monkeypatch):
    monkeypatch.setattr(run_limited.os, "cpu_count", lambda: 8)
    assert run_limited.quota(30) == "CPUQuota=240%"
    assert run_limited.quota(0) == "CPUQuota=16%"


def test_com_a_maquina_ocupada_nada_e_executado(monkeypatch):
    monkeypatch.setattr(run_limited, "measure_free", lambda: 15.0)
    monkeypatch.setattr(run_limited.subprocess, "Popen", lambda *_a, **_k: pytest.fail("não devia executar"))
    assert run_limited.main(["true"]) == 75


def test_o_comando_recebe_os_limites_de_cada_medida(monkeypatch, tmp_path):
    """É por eles que o run-tests.py sabe que uma falha aconteceu com pouca CPU."""
    seen, free = [], iter((80.0, 15.0))

    class Process:
        polls = 0

        def __init__(self, _command, env):
            self.limits = Path(env[run_limited.LIMITS_VARIABLE])

        def poll(self):
            self.polls += 1
            if self.polls < 2:
                return None
            seen.extend(float(line.split()[1]) for line in self.limits.read_text().splitlines())
            return 0

        def wait(self):
            return 0
    group = tmp_path / "grupo"
    group.mkdir()
    shown = type("Shown", (), {"stdout": f"/../../..{group}"})
    monkeypatch.setattr(run_limited, "measure_free", lambda _group=None: next(free))
    monkeypatch.setattr(run_limited.subprocess, "Popen", Process)
    monkeypatch.setattr(run_limited.subprocess, "run", lambda *_a, **_k: shown)
    assert run_limited.main(["true"]) == 0
    assert seen == [70.0, 5.0]


def test_devolve_a_falha_do_comando_que_acaba_no_meio_da_medida(monkeypatch, tmp_path):
    """Uma suíte que falhou saía com 0: o comando acaba quase sempre durante a medida."""
    class Process:
        returncode = None

        def poll(self):
            return self.returncode

        def wait(self):
            self.returncode = 3
            return 3
    shown = type("Shown", (), {"stdout": f"/../../..{tmp_path}/acabou"})
    monkeypatch.setattr(run_limited, "measure_free", lambda _group=None: 80.0)
    monkeypatch.setattr(run_limited.subprocess, "Popen", lambda *_a, **_k: Process())
    monkeypatch.setattr(run_limited.subprocess, "run", lambda *_a, **_k: shown)
    assert run_limited.main(["false"]) == 3
