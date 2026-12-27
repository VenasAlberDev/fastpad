"""Deixar a TV mostrando o computador: troca a entrada e confere; se ela não responde, liga e tenta de novo."""
from __future__ import annotations

import logging
import threading
import time

from ..tv_contract import CANCELLED, DONE, LIMIT_S, NOT_AUTHORIZED, TIMEOUT, NotAuthorized, Result, TvError
from . import discovery, pairing, wake as wake_on_lan
from .session import Session

LOG = logging.getLogger("fastpad.lgtv")

WAKE_AGAIN_S = 2.0                           # sem confirmação e, no Wi-Fi, pode se perder: um só nem sempre liga a TV
PAUSE_S = 0.5
LOOK_AGAIN_S = 10.0                          # sem resposta por este tempo, ela pode estar noutro endereço
CHECKS = 6


def prepare(tv, number: int = 1, *, cancelled: threading.Event | None = None, limit: float = LIMIT_S,
            wake_again: float = WAKE_AGAIN_S, pause: float = PAUSE_S, wake=wake_on_lan.wake, open_session=Session,
            look_again: float = LOOK_AGAIN_S, locate=discovery.locate) -> Result:
    """Espera até a TV confirmar a entrada HDMI `number`. `cancelled` interrompe, como quando o cabo sai no meio."""
    cancelled = cancelled or threading.Event()
    started, waker = time.monotonic(), _Waker(tv, wake, wake_again)
    outcome, looked, session = TIMEOUT, started, open_session(tv)

    def went_elsewhere() -> bool:
        nonlocal tv, session
        host = locate(tv)
        if host:
            session.close()
            tv = pairing.moved(tv, host)
            session = open_session(tv)
        return bool(host)
    try:
        while True:
            if cancelled.is_set():
                outcome = CANCELLED
                break
            if time.monotonic() - started >= limit:
                break
            try:
                if _switched(session, number, cancelled, pause) and session.awake():
                    outcome = DONE
                    break
            except NotAuthorized:            # insistir encheria a TV de pedidos; mas pode ser outra, no endereço que era dela
                if went_elsewhere():
                    continue
                outcome = NOT_AUTHORIZED
                break
            except TvError as exc:
                LOG.debug("LG TV not ready: %s", exc)
                if time.monotonic() - looked >= look_again and not cancelled.is_set():
                    went_elsewhere()
                    looked = time.monotonic()
            if not cancelled.is_set():
                waker.start()
            cancelled.wait(pause)
    finally:
        waker.stop()
        session.close()
    result = Result(outcome, time.monotonic() - started, waker.sent)
    LOG.log(logging.INFO if outcome in (DONE, CANCELLED) else logging.WARNING,
            "LG TV on HDMI %s: %s in %.1f s, Wake-on-LAN sent %s times", number, outcome, result.seconds, result.wakes)
    return result


class _Waker:
    """Pede para a TV ligar até `stop`, numa thread: ao apagar, ela aceita a conexão e não responde, e esperar por
    ela não pode segurar o próximo pedido."""

    def __init__(self, tv, wake, again: float):
        self._tv, self._wake, self._again = tv, wake, again
        self._ended, self._thread, self.sent = threading.Event(), None, 0

    def start(self) -> None:
        """O primeiro sai já; chamar de novo não faz nada."""
        if self._thread is None:
            LOG.info("LG TV not ready; sending Wake-on-LAN every %s s", self._again)
            self._send()
            self._thread = threading.Thread(target=self._run, name="lgtv-wake", daemon=True)
            self._thread.start()

    def _send(self) -> None:
        self.sent += 1
        self._wake(self._tv)

    def _run(self) -> None:
        while not self._ended.wait(self._again):
            self._send()

    def stop(self) -> None:
        self._ended.set()
        if self._thread is not None:
            self._thread.join()


def _switched(session, number: int, cancelled: threading.Event, pause: float) -> bool:
    session.switch_input(number)
    for _ in range(CHECKS):
        if session.showing_input(number):
            return True
        if cancelled.wait(pause):
            break
    return False
