"""A TV numa troca de telas em prova: antes da troca, ela passa a mostrar o computador; se a troca não for mantida, volta."""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from modules import tvs
from modules.tv_contract import DONE, TvError
from .rules import DisplayState, Layout
from .tv_automation import old_script_active

LOG = logging.getLogger("fastpad.displays")

READY_S = 25.0                               # a de verdade costuma levar de 5 a 8 s, e já levou 40: os 15 s da pergunta cobrem o resto
RETURN_S = 10.0                              # acordando, ela ainda demora a responder
PAUSE_S = 0.5


class TvTrial:
    """`start` e `end` voltam na hora. Só com o preparo automático ligado, e nunca junto do script antigo."""

    def __init__(self, *, ready: float = READY_S, limit: float = RETURN_S, pause: float = PAUSE_S):
        self._ready, self._limit, self._pause = ready, limit, pause
        self._turn: _Turn | None = None

    def start(self, state: DisplayState, target: Layout, on_ready: Callable[[bool], None]) -> bool:
        """False se a troca não depende da TV. Senão, `on_ready(mostra o computador?)` vem de outra thread, uma vez, a não ser que `end`
        chegue antes. A saída acesa não diz que ela está ligada: pergunta-se à TV também nesse caso."""
        self.end(kept=False)
        chosen = tvs.automatic(state.monitors)
        monitor = next((each for each in state.monitors if chosen is not None and each.identity == chosen.settings.monitor), None)
        if monitor is None or not any(monitor.connector in place.connectors for place in target) or old_script_active():
            return False
        self._turn = _Turn()
        threading.Thread(target=self._run, args=(chosen, monitor.current_mode is not None, on_ready, self._turn),
                         name="fastpad-tv-trial", daemon=True).start()
        return True

    def end(self, *, kept: bool) -> None:
        turn, self._turn = self._turn, None
        if turn is not None:
            if not kept:
                turn.undo.set()
            turn.ended.set()

    def _run(self, chosen: tvs.Automatic, lit: bool, on_ready, turn: _Turn) -> None:
        module, tv, number = chosen.module, chosen.tv, chosen.settings.input
        before, shows = "", False
        try:
            before = self._elsewhere(module, tv, number)
            shows = module.prepare(tv, number, cancelled=turn.undo, limit=self._ready).outcome == DONE
        except Exception:
            LOG.exception("The TV could not be prepared for the screens on trial")
        if not turn.undo.is_set():
            on_ready(shows)
        turn.ended.wait()
        if not turn.undo.is_set():
            return
        if not before and lit:                # as telas voltam a usá-la: fica no computador
            return
        try:
            self._give_back(module, module.known() or tv, before)        # na própria entrada, sem o computador, só haveria "sem sinal"
        except Exception:
            LOG.exception("The TV did not go back with the screens")

    @staticmethod
    def _elsewhere(module, tv, number: int) -> str:
        """"" também se ela não diz."""
        with module.session(tv) as session:
            try:
                return session.elsewhere(number)
            except TvError:
                return ""

    def _give_back(self, module, tv, where: str) -> None:
        deadline = time.monotonic() + self._limit
        with module.session(tv) as session:
            while True:
                try:
                    session.go_back(where)
                    LOG.info("Screens not kept; the TV went back to %s", where or "its home screen")
                    return
                except TvError as exc:
                    if time.monotonic() >= deadline:
                        LOG.warning("Screens not kept, and the TV could not go back: %s", exc)
                        return
                time.sleep(self._pause)


class _Turn:
    def __init__(self):
        self.undo, self.ended = threading.Event(), threading.Event()
