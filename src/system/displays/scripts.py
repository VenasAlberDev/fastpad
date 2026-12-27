"""Os scripts do usuário que rodam quando os monitores mudam: onde estão e a execução, com limite de tempo. Rodam de onde estão.

Uma cópia por vez de cada script, mesmo entre processos. O que a última execução escreveu fica em `output_file(script)`.
"""
from __future__ import annotations

import errno
import fcntl
import hashlib
import logging
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

import paths
from system.displays.automation_rules import is_script

LOG = logging.getLogger("fastpad.displays")

LIMIT_S = 120.0
TERM_GRACE_S = 3.0
DONE, FAILED, TIMEOUT, BUSY, MISSING, REFUSED = "done", "failed", "timeout", "busy", "missing", "refused"


@dataclass(frozen=True)
class Result:
    outcome: str
    detail: str = ""                         # o código de saída ou o erro do sistema


def path_of(script: str) -> Path:
    """O arquivo de `Rule.script`: um caminho inteiro ou, nas regras antigas, um nome da pasta do FastPad."""
    return Path(script) if script.startswith("/") else paths.scripts_dir() / script


def from_text(text: str) -> str:
    """O caminho que a pessoa escreveu ou colou: aceita `~`, aspas em volta e o endereço `file://` dos gerenciadores de arquivos."""
    text = text.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
    if text.startswith("file://"):
        text = unquote(urlsplit(text).path)
    return os.path.expanduser(text)


def problem(script: str) -> str:
    """`MISSING`, `REFUSED` (sem a permissão de executar) ou ""."""
    path = path_of(script)
    if not is_script(script) or not path.is_file():
        return MISSING
    return "" if os.access(path, os.X_OK) else REFUSED


def _label(script: str) -> str:
    """Nome para a trava e para o log: o do arquivo e, fora da pasta do FastPad, algo que distinga dois de mesmo nome."""
    path = path_of(script)
    if path.parent == paths.scripts_dir():
        return path.name
    return f"{path.name[:100]}-{hashlib.sha256(os.fsencode(path)).hexdigest()[:8]}"


def output_file(script: str) -> Path:
    return paths.log_dir() / "scripts" / f"{_label(script)}.log"


def run(script: str, variables: dict[str, str], limit: float = LIMIT_S, wait_turn: float = 0.0) -> Result:
    """Roda e espera. `wait_turn`: quantos segundos esperar por outra execução do mesmo script."""
    path = path_of(script)
    if not is_script(script) or not path.is_file():
        return Result(MISSING)
    with open(paths.script_lock_path(_label(script)), "w", encoding="utf-8") as lock:        # fechar solta a trava
        if not _take(lock, wait_turn):
            return Result(BUSY)
        output = output_file(script)
        output.parent.mkdir(parents=True, exist_ok=True)
        with open(output, "wb") as stream:
            try:
                process = _start(path, variables, stream)
            except OSError as exc:
                return Result(REFUSED, exc.strerror or str(exc))
            try:
                code = process.wait(limit)
            except subprocess.TimeoutExpired:
                _kill(process)
                return Result(TIMEOUT)
    return Result(FAILED, str(code)) if code else Result(DONE)


def _take(lock, wait_turn: float) -> bool:
    end = time.monotonic() + wait_turn
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if time.monotonic() >= end:
                return False
            time.sleep(0.2)


def _start(path: Path, variables: dict[str, str], stream) -> subprocess.Popen:
    options = {"stdin": subprocess.DEVNULL, "stdout": stream, "stderr": subprocess.STDOUT, "start_new_session": True,
               "cwd": Path.home(), "env": {**os.environ, **variables}}
    try:
        return subprocess.Popen([str(path)], **options)
    except OSError as exc:
        if exc.errno != errno.ENOEXEC:
            raise
        return subprocess.Popen(["/bin/sh", str(path)], **options)       # sem a linha #!, como num terminal


def _kill(process: subprocess.Popen) -> None:
    """O script e o que ele abriu."""
    for number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, number)
        except ProcessLookupError:
            break
        try:
            process.wait(TERM_GRACE_S)
        except subprocess.TimeoutExpired:
            continue
    process.wait()
