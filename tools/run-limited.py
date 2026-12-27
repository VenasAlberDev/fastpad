#!/usr/bin/env python3
"""Roda um comando usando só a CPU livre menos 10% (o desenvolvedor usa o computador enquanto os testes rodam).

A cada 2 s mede quanto os outros programas usam e refaz o limite, imposto pelo systemd a todos os processos do comando.
Cada limite vai também para o arquivo de `LIMITS_VARIABLE`, por onde o tools/run-tests.py sabe quando faltou CPU.
Com a máquina ocupada, espera: continua medindo e começa sozinho quando houver folga.
Uso: python3 tools/run-limited.py [--wait MINUTOS] python3 tools/run-tests.py -j 4
     --wait: quanto esperar pela folga (padrão: 60; com 0, desiste na primeira medida). Sem folga no prazo, sai com 75.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RESERVE = 10            # % da máquina que fica sempre livre
MINIMUM_TO_START = 12   # % da máquina: com menos, os testes que medem tempo falhariam à toa
FLOOR = 2               # % da máquina: o limite nunca é zero, para o comando poder terminar
INTERVAL = 2.0
WAIT_MINUTES = 60.0
STEADY = 3              # medidas seguidas com folga para começar depois de esperar: uma só pode ser um respiro
REPORT_EVERY = 60.0     # s entre os avisos de que ainda está esperando
LIMITS_VARIABLE = "FASTPAD_CPU_LIMITS"     # arquivo com uma linha por medida: "<time.monotonic()> <% permitido>"


def allowance(free: float) -> float:
    """% da máquina que o comando pode usar, dado o % que os outros programas deixam livre."""
    return max(0.0, free - RESERVE)


def cpu_times() -> tuple[float, float]:
    """(total, ocioso) da máquina, em segundos de CPU."""
    fields = [int(value) for value in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
    tick = os.sysconf("SC_CLK_TCK")
    return sum(fields) / tick, (fields[3] + fields[4]) / tick


def used_by(cgroup: Path | None) -> float:
    """Segundos de CPU já usados pelo comando; some com o grupo quando ele termina."""
    try:
        return int((cgroup / "cpu.stat").read_text().split()[1]) / 1e6 if cgroup else 0.0
    except OSError:
        return 0.0


def measure_free(cgroup: Path | None = None) -> float:
    """% da máquina que os outros programas deixam livre durante um intervalo."""
    (total, idle), own = cpu_times(), used_by(cgroup)
    time.sleep(INTERVAL)
    (total_after, idle_after), own_after = cpu_times(), used_by(cgroup)
    return min(100.0, 100 * (idle_after - idle + max(0.0, own_after - own)) / (total_after - total))


def quota(percent: float) -> str:
    """O systemd conta 100% por núcleo."""
    return f"CPUQuota={max(FLOOR, percent) * (os.cpu_count() or 1):.0f}%"


def note_limit(limits: Path, allowed: float) -> None:
    with limits.open("a", encoding="utf-8") as notes:
        notes.write(f"{time.monotonic():.3f} {allowed:.1f}\n")


def wait_for_room(minutes: float) -> float | None:
    """% permitido quando houver folga, ou None se ela não vier no prazo."""
    start = reported = time.monotonic()
    allowed = allowance(measure_free())
    if allowed >= MINIMUM_TO_START:
        return allowed
    if minutes > 0:
        print(f"CPU ocupada: sobrariam {allowed:.0f}% para o comando. Esperando folga por até {minutes:g} min.",
              file=sys.stderr, flush=True)
    steady = 0
    while (now := time.monotonic()) - start < minutes * 60:
        if now - reported >= REPORT_EVERY:
            reported = now
            print(f"Ainda esperando, há {(now - start) / 60:.0f} min: sobrariam {allowed:.0f}%.", file=sys.stderr, flush=True)
        allowed = allowance(measure_free())
        steady = steady + 1 if allowed >= MINIMUM_TO_START else 0
        if steady == STEADY:
            print(f"Folga de {allowed:.0f}% depois de {time.monotonic() - start:.0f} s. Começando.", file=sys.stderr, flush=True)
            return allowed
    print(f"CPU ocupada: sobrariam {allowed:.0f}% para o comando. Nada foi executado.", file=sys.stderr)
    return None


def main(command: list[str]) -> int:
    minutes = WAIT_MINUTES
    if command[:1] == ["--wait"]:
        try:
            minutes = float(command[1])
        except (IndexError, ValueError):
            command = []
        command = command[2:]
    if not command:
        print(__doc__)
        return 2
    allowed = wait_for_room(minutes)
    if allowed is None:
        return 75
    with tempfile.TemporaryDirectory(prefix="fastpad-cpu-") as folder:
        return run(command, allowed, Path(folder) / "limits")


def run(command: list[str], allowed: float, limits: Path) -> int:
    note_limit(limits, allowed)
    unit = f"fastpad-limited-{os.getpid()}.scope"
    lowest = highest = allowed
    process = subprocess.Popen(["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", "-p", quota(allowed),
                                "nice", "-n", "19", *command], env={**os.environ, LIMITS_VARIABLE: str(limits)})
    group = None
    while process.poll() is None:
        if group is None:
            path = subprocess.run(["systemctl", "--user", "show", unit, "-p", "ControlGroup", "--value"],
                                  capture_output=True, text=True).stdout.strip()
            group = Path("/sys/fs/cgroup" + path) if path else None
        if group is None:
            time.sleep(0.1)
            continue
        free = measure_free(group)
        if not group.exists():      # acabou no meio da medida: o uso dele pareceria dos outros
            break
        allowed = allowance(free)
        note_limit(limits, allowed)
        lowest, highest = min(lowest, allowed), max(highest, allowed)
        subprocess.run(["systemctl", "--user", "set-property", "--runtime", unit, quota(allowed)], capture_output=True)
    print(f"Limite de CPU durante a execução: de {lowest:.0f}% a {highest:.0f}% da máquina.")
    return process.wait()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
