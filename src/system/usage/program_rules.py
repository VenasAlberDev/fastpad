"""Uso por programa, regras puras: de qual programa é cada processo e as contas entre duas leituras."""
from __future__ import annotations

from dataclasses import dataclass, field

# Nome curto (/proc/<pid>/stat, até 15 letras) do que sustenta a área de trabalho: nunca é medido nem fechado como programa.
DESKTOP = frozenset((
    "systemd", "Xorg", "lightdm", "gdm-x-session", "cinnamon-sessio", "cinnamon-launch", "cinnamon", "muffin",
    "gnome-session-b", "gnome-shell", "mate-session", "marco", "xfce4-session", "xfwm4", "startplasma-x11", "plasmashell",
    "kwin_x11", "dbus-daemon"))


@dataclass(frozen=True)
class Process:
    parent: int
    ticks: int                  # tempo de CPU usado desde que começou
    start: int                  # com o número, identifica o processo: o sistema reaproveita os números
    name: str = ""


@dataclass(frozen=True)
class ProgramUse:
    percent: float | None = None            # da máquina inteira, como o mostrador da CPU
    memory: int | None = None
    processes: dict = field(default_factory=dict)       # {pid: start}
    gpu: float | None = None                # None: a placa não informa por programa


def parse_process(stat_text: str) -> Process | None:
    """Uma linha de /proc/<pid>/stat. O nome pode ter espaços e parênteses. None se já terminou."""
    name, _close, rest = stat_text.partition("(")[2].rpartition(")")
    fields = rest.split()
    if len(fields) < 20 or fields[0] in ("Z", "X"):
        return None
    return Process(int(fields[1]), int(fields[11]) + int(fields[12]), int(fields[19]), name)


def program_key(window) -> str:
    """Janelas do mesmo programa ficam numa linha só, mesmo de processos diferentes."""
    return window.program.lower()


def group(windows) -> dict:
    """{chave: [janelas]}, na ordem em que vieram."""
    found: dict = {}
    for window in windows:
        found.setdefault(program_key(window), []).append(window)
    return found


def window_owners(found) -> tuple[dict, dict]:
    """`found`: (pid, programa) de cada janela. Devolve ({pid: programa}, {programa: aquele em que é medido}).

    O segundo tem só os programas que dividem um processo, como os do LibreOffice: não há como fechar à força um sem o outro."""
    programs: dict = {}
    for pid, program in found:
        programs.setdefault(pid, {})[program] = None
    roots = {pid: next(iter(names)) for pid, names in programs.items()}
    measured = set(roots.values())
    shared: dict = {}
    for pid, names in programs.items():
        for name in names if len(names) > 1 else ():
            shared[name] = name if name in measured else shared.get(name, roots[pid])
    return roots, shared


def owners(table, roots, protected=frozenset()) -> dict:
    """{pid: programa} de cada processo: o da janela mais próxima, subindo pelos pais. O jogo com janela não soma na Steam.

    `roots`: {pid da janela: programa}. O que é protegido, e o que só chega a uma janela passando por ele, fica sem dono."""
    found: dict = {}
    for pid in table:
        path, current = [], pid
        while current in table and current not in found and current not in path:
            path.append(current)
            if current in roots or current in protected or table[current].name in DESKTOP:
                break
            current = table[current].parent
        last = path[-1] if path else current
        blocked = last in protected or last in table and table[last].name in DESKTOP
        owner = None if blocked else found.get(current, roots.get(last))
        for each in path:
            found[each] = owner
    return {pid: owner for pid, owner in found.items() if owner is not None}


def ticks_between(before, after, pids) -> int:
    """Tempo de CPU que os `pids` gastaram entre duas tabelas. O que nasceu no meio gastou o seu todo nesse tempo."""
    spent = 0
    for pid in pids:
        old = before.get(pid)
        spent += after[pid].ticks - (old.ticks if old is not None and old.start == after[pid].start else 0)
    return max(0, spent)


def heaviest_first(keys, uses, by="percent") -> list:
    """Do mais pesado para o mais leve; sem número, no fim; empatados, na ordem em que estavam. `by`: campo de `ProgramUse`."""
    def weight(key):
        value = getattr(uses.get(key), by, None)
        return -1.0 if value is None else float(value)
    return sorted(keys, key=weight, reverse=True)
