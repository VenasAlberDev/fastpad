"""Mantém a tela de bloqueio (`lock_main.py`) aberta enquanto a opção estiver ligada. Quem chama é o serviço, de tempos em tempos."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time

import paths
from system import instance

LOG = logging.getLogger("fastpad")
STEADY_SECONDS = 60                     # aberta por esse tempo, uma queda não conta como repetida
LONGEST_WAIT = 300


def available() -> bool:
    """Há o bloqueio do Cinnamon que a nossa tela veste? No Mint 27 ele faz parte do próprio Cinnamon, e não há."""
    root = os.environ.get("FASTPAD_SYSTEM_ROOT")         # só nos testes
    return shutil.which("cinnamon-screensaver", path=f"{root}/usr/bin" if root else None) is not None


class LockService:
    def __init__(self, command=None, clock=time.monotonic):
        self.command = command or [sys.executable, str(paths.APP_ROOT / "lock_main.py")]
        self.clock = clock
        self.process, self.started, self.retry_at, self.wait = None, 0.0, 0.0, 0

    def keep(self, wanted):
        """Abre, reabre se caiu, ou encerra. A que cai logo ao abrir espera cada vez mais."""
        if not wanted:
            self.stop()
            self.retry_at = self.wait = 0
            return
        now = self.clock()
        if self.process is not None and self.process.poll() is not None:
            self.wait = 0 if now - self.started >= STEADY_SECONDS else min(LONGEST_WAIT, self.wait * 2 or 2)
            self.retry_at = now + self.wait
            LOG.warning("The lock screen ended (code %s); opening it again in %s s", self.process.returncode, self.wait)
            self.process = None
        if self.process is None and now >= self.retry_at:
            self.started = now
            try:
                self.process = subprocess.Popen(self.command)
            except OSError as exc:
                self.wait = min(LONGEST_WAIT, self.wait * 2 or 2)
                self.retry_at = now + self.wait
                LOG.error("The lock screen could not start: %s", exc)
                return
            LOG.info("Lock screen started pid=%s", self.process.pid)

    def stop(self):
        process, self.process = self.process, None
        if process is not None and process.poll() is None:
            instance.stop(process)
            LOG.info("Lock screen stopped")
