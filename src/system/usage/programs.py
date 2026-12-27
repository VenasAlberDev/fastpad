"""Mede quanto cada programa com janela usa de CPU, GPU (só NVIDIA) e memória, com os processos que ele abriu."""
from __future__ import annotations

import os
from pathlib import Path

from system.processes import protected_process_ids
from system.usage import program_rules, rules
from system.usage.nvidia import NvidiaLibrary
from system.usage.program_rules import ProgramUse
from system.usage.reader import nvidia_cards


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:                     # terminou no meio da leitura, ou é de outro usuário
        return ""


class ProgramReader:
    """`roots()` devolve {pid da janela: programa}, os de agora. Ler tudo leva décimos de segundo: nunca na thread da tela."""

    def __init__(self, roots, proc="/proc", protected=protected_process_ids, sys="/sys", nvidia=None):
        self._roots, self._proc, self._protected = roots, Path(proc), protected
        self._sys, self._nvidia = Path(sys), nvidia if nvidia is not None else NvidiaLibrary()
        self._before = None             # (tabela, total de tempo da máquina) da leitura anterior

    def read(self) -> dict:
        """{programa: ProgramUse}. O uso de CPU precisa de duas leituras: na primeira vem vazio."""
        roots = dict(self._roots())
        table = self._table()
        times = rules.parse_cpu_times(_read(self._proc / "stat"))
        before, self._before = self._before, (table, times)
        processes: dict = {program: [] for program in roots.values()}
        for pid, program in program_rules.owners(table, roots, frozenset(self._protected())).items():
            processes[program].append(pid)
        gpu = self._gpu()
        return {program: self._use(pids, table, times, before, gpu) for program, pids in processes.items() if pids}

    def rest(self):
        """A medição vai pausar: solta a placa, que senão poderia ficar acordada. A leitura seguinte a abre de novo."""
        self._nvidia.close()

    def close(self):
        self._before = None
        self._nvidia.close()

    def _gpu(self) -> dict | None:
        """{pid: %}, somando as placas. A suspensa não é consultada: ninguém a usa, e perguntar a acordaria."""
        found: dict | None = None
        for address, awake in nvidia_cards(self._sys).items():
            used = self._nvidia.processes(address) if awake else {}
            if used is not None:
                found = found or {}
                for pid, percent in used.items():
                    found[pid] = found.get(pid, 0) + percent
        return found

    def _use(self, pids, table, times, before, gpu) -> ProgramUse:
        percent = None
        if before is not None and before[1] is not None and times is not None:
            percent = rules.percent_of(program_rules.ticks_between(before[0], table, pids), times[1] - before[1][1])
        sizes = [size for size in map(self._memory, pids) if size is not None]
        return ProgramUse(percent, sum(sizes) if sizes else None, {pid: table[pid].start for pid in pids},
                          None if gpu is None else min(100.0, float(sum(gpu.get(pid, 0) for pid in pids))))

    def _table(self) -> dict:
        found = {}
        for name in os.listdir(self._proc):
            process = program_rules.parse_process(_read(self._proc / name / "stat")) if name.isdigit() else None
            if process is not None:
                found[int(name)] = process
        return found

    def _memory(self, pid) -> int | None:
        """A parte que cabe ao processo (Pss): somar o que ele divide com os irmãos contaria a mesma memória várias vezes."""
        for line in _read(self._proc / str(pid) / "smaps_rollup").splitlines():
            if line.startswith("Pss:"):
                return int(line.split()[1]) * 1024
        return None
