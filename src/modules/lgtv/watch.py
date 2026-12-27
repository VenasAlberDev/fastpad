"""O que a TV mostra agora: uma pergunta curta, repetida por quem a vigia, na mesma conexão."""
from __future__ import annotations

import logging
import time

from ..tv_contract import DENIED, OFF, OTHER, SHOWS, SILENT, Look, NotAuthorized, TvError, TvWatch
from . import discovery, pairing
from .session import Session, input_app

LOG = logging.getLogger("fastpad.lgtv")

LOOK_AGAIN_S = 30.0                          # muda sem resposta por este tempo, ela pode estar noutro endereço


class Watch(TvWatch):
    """`look` espera a rede. Um só dono, numa thread só; feche com `close`."""

    def __init__(self, *, open_session=Session, locate=discovery.locate, look_again: float = LOOK_AGAIN_S):
        self._open_session, self._locate, self._look_again = open_session, locate, look_again
        self._tv, self._session, self._denied = None, None, False
        self._since = 0.0                    # última resposta, ou última procura

    def close(self) -> None:
        session, self._tv, self._session, self._denied = self._session, None, None, False
        if session is not None:
            session.close()

    def look(self, tv, number: int) -> Look:
        if tv != self._tv:
            self.close()
            self._tv, self._session, self._since = tv, self._open_session(tv), time.monotonic()
        if self._denied:                     # perguntar de novo faria a TV pedir o pareamento a cada vez
            self._search()
            return Look(DENIED)
        try:
            if not self._session.awake():
                return self._answered(Look(OFF))
            app = self._session.app()
        except NotAuthorized:
            LOG.warning("The LG TV does not accept the key; pair it again")
            self._session.close()
            self._denied = True
            return Look(DENIED)
        except TvError as exc:
            LOG.debug("The LG TV did not say what it shows: %s", exc)
            self._search()
            return Look(SILENT)
        return self._answered(Look(SHOWS if app == input_app(number) else OTHER, app))

    def _answered(self, look: Look) -> Look:
        self._since = time.monotonic()
        return look

    def _search(self) -> None:
        """Se ela mudou de endereço, `moved` o grava, e a próxima pergunta já vai para lá."""
        if time.monotonic() - self._since >= self._look_again:
            host = self._locate(self._tv)
            if host:
                pairing.moved(self._tv, host)
            self._since = time.monotonic()
