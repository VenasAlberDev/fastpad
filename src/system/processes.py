"""Processos dos aplicativos configurados: achar, saber a família (o que abriram) e fechar."""
from __future__ import annotations

import logging
import os
import re
import shlex
import signal
import subprocess
import time
from pathlib import Path

from launcher.rules import build_launch_argv

LOG = logging.getLogger("fastpad")


def _process_ids():
    try:
        return [int(name) for name in os.listdir("/proc") if name.isdigit()]
    except OSError:
        return []


def _read_proc(pid, name):
    """Um arquivo de /proc/<pid>. `os.open` em vez de `Path`: o monitor lê centenas a cada fotografia."""
    descriptor = os.open(f"/proc/{pid}/{name}", os.O_RDONLY | os.O_CLOEXEC)
    try:
        chunks = []
        while chunk := os.read(descriptor, 65536):
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def application_process_pids(app):
    """Find processes belonging to a configured app without broad substring matches."""
    command = str((app or {}).get("command", "")).strip()
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = []
    if not tokens:
        return []
    # Flatpak exposes app identities through its own process registry; use that
    # instead of guessing from the generic `flatpak` wrapper process.
    if Path(tokens[0]).name == "flatpak" and "run" in tokens:
        try:
            app_id = tokens[tokens.index("run") + 1]
            result = subprocess.run(
                ["flatpak", "ps", "--columns=application,pid"],
                capture_output=True, text=True, timeout=1, check=False,
            )
            matched = []
            for line in result.stdout.splitlines():
                fields = line.split()
                if len(fields) >= 2 and fields[0] == app_id and fields[-1].isdigit():
                    matched.append(int(fields[-1]))
            return matched
        except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
            return []

    identity = _app_process_identity(app)
    if identity is None:
        return []
    target, script = identity
    if script == "":
        return []           # interpretador sem script/código: não há como saber qual processo é o app
    protected = _own_ancestor_pids()
    found = []
    for pid in _process_ids():
        if pid in protected:
            continue
        try:
            stat = _read_proc(pid, "stat").decode("utf-8", errors="replace")
            state_fields = stat.rsplit(")", 1)[-1].strip().split()
            if state_fields and state_fields[0] in {"Z", "X"}:
                continue
            comm = _read_proc(pid, "comm").decode("utf-8", errors="replace").strip().casefold()
            raw = _read_proc(pid, "cmdline").split(b"\0")
            argv0 = os.fsdecode(raw[0]).strip() if raw and raw[0] else ""
            argv0_base = argv0.rstrip("/").rsplit("/", 1)[-1].casefold()
            if target == comm or target == argv0_base:
                if script is None or _argv_has_script([os.fsdecode(part) for part in raw[1:]], script):
                    found.append(pid)
        except (OSError, PermissionError, ProcessLookupError):
            continue
    return found


# Executáveis que só rodam o programa de verdade (passado como argumento): o nome deles não identifica
# o app. `python3 jogo.py` casando só por "python3" pegava todo processo Python do usuário, inclusive o
# monitor (code review da 1.0.0-beta.1).
_INTERPRETER_NAME = re.compile(
    r"(?:python|pypy|perl|ruby|lua|php)[\d.]*|sh|bash|dash|zsh|ksh|mksh|fish|node|nodejs|java|"
    r"wine|wine64|mono|luajit")


def _app_process_identity(app):
    """(nome do executável, script) que identificam os processos do app configurado.

    script é None para um executável próprio (casa só pelo nome), o primeiro argumento que não é
    opção para um interpretador, ou "" quando o interpretador não recebe nenhum. `env VAR=x cmd`
    vale como `cmd`.
    """
    app = app or {}
    try:
        tokens = build_launch_argv(app.get("command", ""), app.get("arguments", ""))
    except ValueError:
        return None
    if Path(tokens[0]).name == "env":
        rest = tokens[1:]
        while rest and (rest[0].startswith("-") or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", rest[0])):
            rest = rest[1:]
        if rest:
            tokens = rest
    target = Path(tokens[0]).name.casefold()
    if not target:
        return None
    if not _INTERPRETER_NAME.fullmatch(target):
        return target, None
    script = next((token for token in tokens[1:] if token and not token.startswith("-")), "")
    return target, script


def _argv_has_script(args, script):
    """O processo recebeu o script do app (mesmo texto, ou o mesmo arquivo por caminho absoluto)."""
    if script in args:
        return True
    if not os.path.isabs(script):
        return False
    real = os.path.realpath(script)
    return any(os.path.isabs(arg) and os.path.realpath(arg) == real for arg in args)


def _own_ancestor_pids():
    """Este processo e seus ancestrais (o monitor que abriu o Launcher, por exemplo): nunca são o app."""
    protected, pid = set(), os.getpid()
    while pid > 1 and pid not in protected:
        protected.add(pid)
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
            pid = int(stat.rsplit(")", 1)[-1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return protected


def is_application_running(app):
    return bool(application_process_pids(app))


def process_table():
    """{pid: (ppid, sid, starttime)} de todos os processos vivos (lido de /proc)."""
    table = {}
    for pid in _process_ids():
        try:
            stat = _read_proc(pid, "stat").decode("utf-8", errors="replace")
            fields = stat.rsplit(")", 1)[-1].split()
            if fields[0] in {"Z", "X"}:
                continue
            table[pid] = (int(fields[1]), int(fields[3]), int(fields[19]))
        except (OSError, ValueError, IndexError):
            continue
    return table


def _cgroup_scope(pid):
    """Nome do scope systemd dedicado ao app (app-<nome>-<pid>.scope) ou ''."""
    try:
        text = Path(f"/proc/{int(pid)}/cgroup").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for line in text.splitlines():
        name = line.rsplit("/", 1)[-1]
        if re.fullmatch(r"app-.+-\d+\.scope", name):
            return name
    return ""


def protected_process_ids(table=None):
    """O próprio Launcher e seus ancestrais nunca são fechados."""
    table = table if table is not None else process_table()
    protected, pid = set(), os.getpid()
    while pid and pid not in protected:
        protected.add(pid)
        pid = table.get(pid, (0,))[0]
    return protected


def application_family(root_pids, table=None):
    """Processos abertos pelo app: descendentes (por PPID), mesma sessão (se o app é líder dela) e o
    mesmo scope systemd dedicado. Devolve {pid: starttime}; os próprios `root_pids` não entram."""
    table = table if table is not None else process_table()
    roots = {int(pid) for pid in root_pids}
    children = {}
    for pid, (ppid, _sid, _start) in table.items():
        children.setdefault(ppid, []).append(pid)
    family, queue = set(), list(roots)
    while queue:
        for child in children.get(queue.pop(), ()):
            if child not in family and child not in roots:
                family.add(child)
                queue.append(child)
    for root in roots:
        entry = table.get(root)
        if entry and entry[1] == root:                 # líder de sessão (o Launcher usa start_new_session)
            family.update(pid for pid, (_p, sid, _s) in table.items() if sid == root and pid not in roots)
        scope = _cgroup_scope(root)
        if scope and scope.endswith(f"-{root}.scope"):
            family.update(pid for pid in table if pid not in roots and _cgroup_scope(pid) == scope)
    family -= protected_process_ids(table)
    return {pid: table[pid][2] for pid in family if pid in table}


def _signal_pids(pids, sig):
    sent = []
    for pid in pids:
        try:
            os.kill(pid, sig)
            sent.append(pid)
        except (ProcessLookupError, PermissionError, OSError):
            continue
    return sent


def close_application_processes(app, kill_children=True, grace=2.0):
    """Fecha o app e, por padrão, os processos que ele abriu (ex.: um emulador aberto pelo Heroic).

    Pede o fim (SIGTERM) a todos — filhos primeiro; o que não sair em `grace` segundos leva SIGKILL.
    O conjunto é fotografado ANTES de fechar o app (filhos órfãos mudam de pai depois)."""
    command = str((app or {}).get("command", "")).strip()
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = []
    if tokens and Path(tokens[0]).name == "flatpak" and "run" in tokens:
        try:
            app_id = tokens[tokens.index("run") + 1]
            result = subprocess.run(["flatpak", "kill", app_id], capture_output=True, text=True, timeout=8, check=False)
            return result.returncode == 0
        except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
            return False
    pids = application_process_pids(app)
    family = application_family(pids) if (kill_children and pids) else {}
    if family:
        LOG.info("Closing %s and %d process(es) it opened: %s",
                 (app or {}).get("name", "application"), len(family), sorted(family))
    terminated = bool(_signal_pids(sorted(family, reverse=True), signal.SIGTERM))
    terminated = bool(_signal_pids(pids, signal.SIGTERM)) or terminated
    if kill_children and (family or pids):
        # Modo agressivo: quem não sair em `grace` segundos (app ou filho) leva SIGKILL.
        watched = {**family, **{pid: process_table().get(pid, (0, 0, None))[2] for pid in pids}}
        deadline = time.monotonic() + max(0.0, float(grace))
        survivors = []
        while True:
            table = process_table()
            survivors = [pid for pid, start in watched.items() if pid in table and table[pid][2] == start]
            if not survivors or time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        if survivors:
            LOG.info("Forcing %s to end (SIGKILL)", sorted(survivors))
            _signal_pids(survivors, signal.SIGKILL)
    return terminated
