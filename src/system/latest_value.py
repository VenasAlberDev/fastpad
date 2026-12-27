"""Manda ao sistema só o último valor pedido: arrastar uma barra pede muitos seguidos."""
from __future__ import annotations

import threading
from typing import Callable


class LatestValue:
    """`send(valor)` volta na hora; `write(valor)` roda numa thread, um de cada vez. `merge(o que esperava, o novo)`: o que
    escrever no lugar dos dois; sem ele, só o novo."""

    def __init__(self, write: Callable[[object], object], merge: Callable[[object, object], object] | None = None):
        self._write, self._merge = write, merge
        self._lock = threading.Lock()
        self._waiting: list = []             # vazia ou com o último valor ainda não escrito
        self._busy = False

    @property
    def busy(self) -> bool:
        return self._busy

    def send(self, value) -> None:
        with self._lock:
            if self._waiting and self._merge:
                value = self._merge(self._waiting[0], value)
            self._waiting = [value]
            if self._busy:
                return
            self._busy = True
        threading.Thread(target=self._run, name="fastpad-latest-value", daemon=True).start()

    def _run(self) -> None:
        while True:
            with self._lock:
                if not self._waiting:
                    self._busy = False
                    return
                value = self._waiting.pop()
            try:
                self._write(value)
            except Exception:
                with self._lock:
                    self._busy = False
                raise
