"""Uma linha de execução própria para o que demora a responder, na ordem em que foi pedido, sem parar o desenho da tela."""
from __future__ import annotations

import queue
import threading

from ..gtk import GLib


class Worker:
    """`do(função, pronto)`: `pronto(resultado, exceção)` roda na linha da tela. Depois de `stop`, nada mais chega a ela."""

    def __init__(self):
        self.jobs, self.pending, self.stopped = queue.SimpleQueue(), 0, False
        threading.Thread(target=self._run, name="lock-worker", daemon=True).start()

    def do(self, function, done):
        self.pending += 1
        self.jobs.put((function, done))

    def tell(self, function, *arguments):
        """Da linha de trabalho para a da tela, na ordem."""
        def run():
            if not self.stopped:
                function(*arguments)
            return False
        GLib.idle_add(run, priority=GLib.PRIORITY_DEFAULT)

    def stop(self):
        self.stopped = True
        self.jobs.put(None)

    def _run(self):
        while (job := self.jobs.get()) is not None and not self.stopped:
            function, done = job
            result = error = None
            try:
                result = function()
            except Exception as exc:
                error = exc
            self.tell(self._finish, done, result, error)

    def _finish(self, done, result, error):
        self.pending -= 1
        done(result, error)
