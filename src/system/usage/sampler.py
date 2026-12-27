"""Mede o uso do sistema de tempos em tempos, numa thread própria, enquanto a tela estiver aberta."""
from __future__ import annotations

import logging
import threading

from system.usage.reader import UsageReader

LOG = logging.getLogger("fastpad")
INTERVAL = 1.0
FIRST_INTERVAL = 0.3            # a segunda leitura, que completa os números, vem logo
RESUMED_INTERVAL = 1.0          # a primeira depois da pausa traz a média da pausa inteira: a de agora também vem logo


class UsageSampler:
    """`on_usage` é chamado na thread da medição. Depois de `stop`, nada mais é lido; uma leitura já começada termina.

    Em pausa, nada é lido, e a última leitura fica guardada: a seguinte já sai completa."""

    def __init__(self, on_usage, reader=UsageReader, interval=INTERVAL):
        self._on_usage = on_usage
        self._new_reader = reader
        self._interval = interval
        self._stopped = threading.Event()
        self._awake = threading.Event()
        self._awake.set()
        self.thread = threading.Thread(target=self._run, name="fastpad-usage", daemon=True)

    def start(self):
        self.thread.start()

    @property
    def running(self) -> bool:
        return not self._stopped.is_set()

    def pause(self):
        self._awake.clear()

    def resume(self):
        self._awake.set()

    def stop(self):
        self._stopped.set()
        self._awake.set()               # a thread em pausa também termina

    def _run(self):
        reader = self._new_reader()
        wait = min(FIRST_INTERVAL, self._interval)
        try:
            while not self._stopped.is_set():
                usage = reader.read()
                if self._stopped.is_set():
                    break
                self._on_usage(usage)
                self._stopped.wait(wait)
                wait = self._interval
                if not self._awake.is_set():
                    reader.rest()
                    self._awake.wait()
                    wait = min(RESUMED_INTERVAL, self._interval)
        except Exception:
            LOG.exception("System usage reading stopped")
        finally:
            reader.close()
