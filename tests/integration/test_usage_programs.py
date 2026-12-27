"""Uso por programa em árvores falsas de /proc, e o fechamento forçado com processos de verdade, criados aqui."""
from __future__ import annotations

import signal
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from gui_support import wait_for  # noqa: E402
from system import processes  # noqa: E402
from system.usage.programs import ProgramReader  # noqa: E402

MIB = 1024 ** 2


class Machine:
    def __init__(self, root):
        self.root = root
        self.used, self.asked = {}, []
        self.reader = ProgramReader(lambda: {10: "firefox", 20: "jogo"}, root, protected=lambda: set(), sys=root / "sys", nvidia=self)

    def processes(self, address):
        self.asked.append(address)
        return self.used

    def close(self):
        pass

    def card(self, status="active"):
        device = self.root / "sys/class/drm/card1/device"
        (device / "power").mkdir(parents=True, exist_ok=True)
        (device / "vendor").write_text("0x10de\n")
        (device / "power/runtime_status").write_text(status)

    def process(self, pid, parent, ticks, pss_kib=None):
        folder = self.root / str(pid)
        folder.mkdir(exist_ok=True)
        (folder / "stat").write_text(f"{pid} (p) S {parent} 0 0 0 0 0 0 0 0 0 {ticks} 0 0 0 0 0 0 0 5 0 0\n")
        if pss_kib is not None:
            (folder / "smaps_rollup").write_text(f"00-ff ---p 0 00:00 0 [rollup]\nRss: 99999 kB\nPss: {pss_kib} kB\nPss_Dirty: 1 kB\n")

    def total(self, ticks):
        (self.root / "stat").write_text(f"cpu {ticks} 0 0 0 0 0 0 0\n")


def test_soma_os_processos_do_programa(tmp_path):
    machine = Machine(tmp_path)
    machine.total(1000)
    machine.process(10, 1, 100, 1024)
    machine.process(11, 10, 50, 2048)
    machine.process(30, 1, 500, 4096)
    first = machine.reader.read()
    assert set(first) == {"firefox"}, "a janela cujo processo não existe fica sem números"
    assert (first["firefox"].percent, first["firefox"].memory) == (None, 3 * MIB)
    assert first["firefox"].processes == {10: 5, 11: 5}
    machine.total(1200)
    machine.process(10, 1, 120)
    machine.process(11, 10, 80)
    machine.process(30, 1, 650)
    assert machine.reader.read()["firefox"].percent == 25


def test_memoria_que_nao_se_pode_ler_vem_vazia(tmp_path):
    machine = Machine(tmp_path)
    machine.process(10, 1, 100)
    use = machine.reader.read()["firefox"]
    assert use.memory is None and use.percent is None


def test_gpu_soma_os_processos_do_programa_e_a_placa_suspensa_nao_e_acordada(tmp_path):
    machine = Machine(tmp_path)
    machine.process(10, 1, 100)
    machine.process(11, 10, 50)
    gpu = lambda: machine.reader.read()["firefox"].gpu  # noqa: E731
    assert gpu() is None, "sem placa que informe, não é zero"
    machine.card()
    machine.used = {10: 12.0, 11: 30.0, 99: 50.0}
    assert gpu() == 42
    machine.used = {}
    assert gpu() == 0
    machine.used = None
    assert gpu() is None
    machine.asked.clear()
    machine.card("suspended")
    assert (gpu(), machine.asked) == (0, [])


STUBBORN = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('pronto', flush=True); time.sleep(60)"


def test_encerra_a_forca_quem_ignora_o_pedido():
    child = subprocess.Popen([sys.executable, "-c", STUBBORN], stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline() == "pronto\n"
        start = processes.process_table()[child.pid][2]
        processes.end_processes({child.pid: start + 1}, grace=0.2)
        assert child.poll() is None, "o número é de outro processo: não se toca nele"
        processes.end_processes({child.pid: start}, grace=0.2)
        assert wait_for(lambda: child.poll() is not None)
        assert child.returncode == -signal.SIGKILL
    finally:
        child.kill()
        child.wait()
        child.stdout.close()


def test_nunca_encerra_o_proprio_fastpad(monkeypatch):
    sent = []
    monkeypatch.setattr(processes, "_signal_pids", lambda pids, sig: sent.extend(pids))
    table = processes.process_table()
    processes.end_processes({pid: table[pid][2] for pid in processes.protected_process_ids(table) if pid in table}, grace=0)
    assert sent == []
