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


@pytest.fixture
def machine(monkeypatch):
    """`machine(medidas)`: cada medida leva 2 s de um relógio de mentira; a última se repete. Devolve o que foi executado."""
    clock, started = [0.0], []

    def prepare(*free):
        left = list(free)

        def measure():
            clock[0] += run_limited.INTERVAL
            return left.pop(0) if len(left) > 1 else left[0]
        monkeypatch.setattr(run_limited, "measure_free", measure)
        monkeypatch.setattr(run_limited.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(run_limited, "run", lambda command, allowed, _limits: started.append((command, allowed, clock[0])) or 0)
        return started
    return prepare


def test_com_folga_comeca_na_primeira_medida(machine):
    started = machine(80.0)
    assert run_limited.main(["true"]) == 0
    assert started == [(["true"], 70.0, 2.0)]


def test_com_a_maquina_ocupada_espera_e_comeca_sozinho(machine):
    started = machine(15.0, 5.0, 60.0, 50.0, 40.0)
    assert run_limited.main(["true"]) == 0
    assert started == [(["true"], 30.0, 10.0)]


def test_um_respiro_da_maquina_nao_basta_para_comecar(machine):
    started = machine(5.0, 60.0, 60.0, 5.0, 60.0, 60.0, 60.0)
    assert run_limited.main(["true"]) == 0
    assert started[0][2] == 14.0


@pytest.mark.parametrize("wait, seconds", [("0", 2), ("1", 60)])
def test_sem_folga_no_prazo_nada_e_executado(machine, wait, seconds):
    started = machine(15.0)
    assert run_limited.main(["--wait", wait, "true"]) == 75
    assert started == [] and run_limited.time.monotonic() == seconds


@pytest.mark.parametrize("command", [[], ["--wait"], ["--wait", "x", "true"], ["--wait", "5"]])
def test_sem_comando_ou_com_prazo_invalido_mostra_o_uso(machine, command):
    started = machine(80.0)
    assert run_limited.main(command) == 2 and started == []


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
