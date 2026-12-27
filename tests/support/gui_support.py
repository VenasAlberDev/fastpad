"""Infraestrutura para testes que abrem a GUI GTK real do configurador.

- Usa um servidor X isolado (variável GAMEPAD_TEST_DISPLAY, Xvfb ou Xephyr), um só por processo.
  Se nenhum estiver disponível, o arquivo inteiro vira *skip* visível, e o `run-tests.py` conta o
  processo como falha. Nunca há falso verde.
- HOME e XDG_RUNTIME_DIR temporários: `read_config()` grava em config.json, e o
  config.json real do usuário nunca pode ser tocado por testes.
- `find_gamepad` é neutralizado: um teste nunca captura (EVIOCGRAB) um controle real.

IMPORTANTE: chame `bootstrap()` ANTES de importar qualquer módulo de `src/`.
"""
from __future__ import annotations

import atexit
import ctypes
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
_children: list[subprocess.Popen] = []
_tmps: list[tempfile.TemporaryDirectory] = []
_display: str | None = None


class Skip(Exception):
    pass


def _cleanup():
    for child in _children:
        try:
            child.terminate()
            child.wait(timeout=3)
        except Exception:
            pass
    for tmp in _tmps:
        tmp.cleanup()


atexit.register(_cleanup)


def _hide_nested_window(number: str):
    """Xephyr abre uma janela na tela do usuário; minimiza para os testes não piscarem nela."""
    xdotool = shutil.which("xdotool")
    if not xdotool:
        return
    import time
    for _ in range(40):
        found = subprocess.run([xdotool, "search", "--name", f"Xephyr on :{number}"],
                               capture_output=True, text=True).stdout.split()
        if found:
            for window in found:
                subprocess.run([xdotool, "windowminimize", window], capture_output=True)
            return
        time.sleep(0.05)


_LIBC = ctypes.CDLL(None)
_PR_SET_PDEATHSIG = 1


def _die_with_parent():
    """No processo filho: o kernel o encerra quando o teste acaba, até por SIGKILL, em que o `atexit` não roda."""
    _LIBC.prctl(_PR_SET_PDEATHSIG, signal.SIGTERM)


def _start_x_server() -> str:
    explicit = os.environ.get("GAMEPAD_TEST_DISPLAY")
    if explicit:
        return explicit
    for binary, extra in (("Xvfb", ["-screen", "0", "1400x1000x24"]),
                          ("Xephyr", ["-screen", "1400x1000", "-ac", "-br"])):
        exe = shutil.which(binary)
        if not exe:
            continue
        if binary == "Xephyr" and not os.environ.get("DISPLAY"):
            continue
        read_fd, write_fd = os.pipe()
        child = subprocess.Popen(
            [exe, "-displayfd", str(write_fd), *extra],
            pass_fds=(write_fd,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            preexec_fn=_die_with_parent,
        )
        os.close(write_fd)
        _children.append(child)
        with os.fdopen(read_fd) as reader:
            number = reader.readline().strip()
        if number.isdigit():
            if binary == "Xephyr":
                _hide_nested_window(number)
            return f":{number}"
        child.terminate()
    raise Skip("nenhum servidor X de teste disponível (Xvfb/Xephyr/GAMEPAD_TEST_DISPLAY)")


def start_display() -> str:
    """Devolve o DISPLAY de teste do processo, subindo o servidor X só na primeira chamada.

    Levanta `Skip` se não houver servidor X de teste disponível.
    """
    global _display
    if _display is None:
        _display = _start_x_server()
    return _display


def skip_without_display(exc: Skip):
    """Torna visível a falta de servidor X: *skip* no pytest, erro fora dele."""
    if "pytest" in sys.modules:
        import pytest
        pytest.skip(f"GUI: {exc}", allow_module_level=True)
    raise SystemExit(f"SKIP (falha): {exc}")


def focused_in(window, widgets):
    """Qual dos `widgets` tem o foco; o GTK pode dá-lo a um filho interno deles."""
    widget = window.get_focus()
    while widget is not None and widget not in widgets:
        widget = widget.get_parent()
    return widget


def bootstrap() -> Path:
    """Prepara DISPLAY e HOME isolados. Retorna o HOME temporário."""
    try:
        display = start_display()
    except Skip as exc:
        skip_without_display(exc)
    tmp = tempfile.TemporaryDirectory(prefix="fastpad-test-")
    _tmps.append(tmp)
    home = Path(tmp.name)
    runtime = home / "run"
    runtime.mkdir(mode=0o700)
    import setup_support
    os.environ.update(
        FASTPAD_SYSTEM_ROOT=str(setup_support.prepared_system(home / "system")),     # nada falta, seja qual for a máquina
        DISPLAY=display, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
        XDG_CONFIG_HOME=str(home / ".config"),
        DBUS_SESSION_BUS_ADDRESS=f"unix:path={runtime}/no-session-bus",      # nem o Cinnamon real (telas, brilho)
        PULSE_SERVER=f"unix:{runtime}/no-sound",      # nem o volume real
        FASTPAD_LOCAL_DEFAULTS="",        # nem os padrões pessoais de quem desenvolve
        FASTPAD_NO_POWER="1",             # nenhum teste suspende nem desliga o computador
        FASTPAD_NO_EVDEV_CAPTURE="1",     # a captura de teclas por evdev nunca lê /dev/input real em teste
    )
    os.environ.pop("WAYLAND_DISPLAY", None)
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))
    return home


def write_config(home: Path, data: dict) -> Path:
    import json
    path = home / ".config" / "fastpad" / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def pump(ms: int = 200):
    """Processa eventos GTK por `ms` milissegundos (sem bloquear o teste)."""
    from gi.repository import GLib
    import time
    end = time.monotonic() + ms / 1000.0
    context = GLib.MainContext.default()
    while time.monotonic() < end:
        while context.pending():
            context.iteration(False)
        time.sleep(0.005)


def pump_until(predicate, timeout_ms: int = 3000, step_ms: int = 20) -> bool:
    import time
    end = time.monotonic() + timeout_ms / 1000.0
    while time.monotonic() < end:
        pump(step_ms)
        if predicate():
            return True
    return bool(predicate())



def wait_app(dialog):
    """O Launcher procura o aplicativo aberto, ou o traz para a frente, numa thread: espera a resposta, se há pedido."""
    if dialog.app_request is not None:
        assert pump_until(lambda: dialog.app_request is None), "sem resposta"


def shown(window) -> bool:
    """A janela está na tela: mapeada e visível no X."""
    gdk_window = window.get_window()
    return window.get_mapped() and gdk_window is not None and gdk_window.is_viewable()


def wait_shown(window, timeout_ms: int = 3000) -> None:
    """Espera a janela aparecer e o tamanho dela parar de mudar (no lugar de uma espera fixa depois de abrir ou
    redimensionar); falha com mensagem se não acontecer no prazo."""
    last = [None]

    def settled():
        size = (window.get_allocated_width(), window.get_allocated_height())
        stable, last[0] = size == last[0], size
        return shown(window) and stable
    if not pump_until(settled, timeout_ms):
        raise AssertionError(f"a janela {window.get_title()!r} não apareceu em {timeout_ms} ms "
                             f"(mapeada={window.get_mapped()}, tamanho={last[0]})")


def wait_for(predicate, timeout_s: float = 3.0, step_s: float = 0.01) -> bool:
    """Espera algo feito por outra thread, sem rodar o laço do GTK (para isso, `pump_until`)."""
    import time
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(step_s)
    return bool(predicate())
