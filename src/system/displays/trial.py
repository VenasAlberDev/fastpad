"""Uma troca de telas em prova, vista pela janela: o processo de `guard.py` a aplica e a desfaz sem confirmação."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

from . import guard
from .rules import DisplayState, Layout

LOG = logging.getLogger("fastpad.displays")


class Trial:
    """Começa a trocar ao ser criada. `on_event(evento, detalhe)` vem de outra thread, com os eventos de `guard.py`; o
    último é sempre um que não `APPLIED`. OSError se o processo não abrir (nada mudou).
    `safe`, `distrust` e `mark` (o arquivo de `guard.hold`, que passa ao processo): os do pedido de `guard.py`."""

    def __init__(self, state: DisplayState, layout: Layout, seconds: float, on_event: Callable[[str, str], None], *,
                 safe: Layout = (), distrust: bool = False, mark=None):
        wanted = guard.dump_layout(layout)
        LOG.info("DISPLAYS asked %s; now %s", wanted, guard.dump_layout(state.layout))     # sem isto, uma recusa não se explica
        self._on_event = on_event
        request = {"layout": wanted, "serial": state.serial, "seconds": seconds, "safe": guard.dump_layout(safe), "distrust": distrust}
        if mark:
            request["mark"] = mark.fileno()
        try:
            self._process = subprocess.Popen(
                [sys.executable, str(Path(guard.__file__).resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                text=True, start_new_session=True, pass_fds=(mark.fileno(),) if mark else ())
        finally:
            if mark:
                mark.close()                 # a trava continua presa enquanto o processo a tiver
        self._send(request)
        threading.Thread(target=self._listen, name="fastpad-display-trial", daemon=True).start()

    def keep(self) -> None:
        """Fica com a troca. Só vale com o evento `KEPT`: a contagem pode ter vencido antes."""
        self._send(guard.KEEP)

    def revert(self) -> None:
        self._send(guard.REVERT)

    def _send(self, message) -> None:
        try:
            self._process.stdin.write(json.dumps(message) + "\n")
            self._process.stdin.flush()
        except (OSError, ValueError):
            LOG.debug("The display guard is already gone")

    def _listen(self) -> None:
        last = guard.APPLIED
        for line in self._process.stdout:
            try:
                last, detail = json.loads(line)
            except ValueError:
                continue
            LOG.info("DISPLAYS %s %s", last, detail)
            self._on_event(last, detail)
        self._process.wait()
        if last == guard.APPLIED:            # morreu sem dizer como ficou
            self._on_event(guard.STUCK, "")
        self._process.stdin.close()
