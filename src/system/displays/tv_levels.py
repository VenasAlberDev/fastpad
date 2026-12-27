"""A luz e o som da própria TV, para a aba Tela e som. Tudo aqui espera a rede: nunca na thread da interface."""
from __future__ import annotations

import logging
import threading

from modules import tvs
from modules.tv_contract import NotAuthorized, TvError
from .. import sound
from .rules import DisplayState, Monitor

LOG = logging.getLogger("fastpad.displays")


def paired_tv(state: DisplayState | None) -> Monitor | None:
    """A TV pareada, se está conectada: a que se reconheceu ao parear ou, sem isso, a que houver da marca dela."""
    module = tvs.paired(state.monitors) if state is not None else None
    if module is None:
        return None
    wanted = module.load_settings().monitor or tvs.connected(module, state.monitors)
    return next((each for each in state.monitors if each.identity == wanted), None)


class TvLevels:
    """Uma conexão só, aberta no primeiro pedido e trocada se a TV pareada mudar. As falhas viram None ou False."""

    def __init__(self):
        self._lock = threading.Lock()
        self._module = None                  # o da última leitura: é a TV dela que as barras mudam
        self._tv = self._session = None
        self._denied = None                  # a TV que recusou a chave: pedir de novo faria a pergunta aparecer nela outra vez

    def read(self, monitor: Monitor) -> dict:
        """`tv-light` e `tv-volume`, só com a tela dela acesa. O som, só se é a TV que o muda (e não um aparelho ligado nela)."""
        if monitor.current_mode is None:
            return {"tv-light": None, "tv-volume": None}
        self._module = tvs.paired((monitor,))
        light, volume = self._try(lambda session: session.light()), self._try(lambda session: session.volume())
        return {"tv-light": light, "tv-volume": sound.Level(volume.percent, volume.muted) if volume and volume.adjustable else None}

    def write_light(self, percent: int) -> bool:
        return self._try(lambda session: session.set_light(percent) or True) is not None

    def send_volume(self, change: sound.Change) -> bool:
        def work(session):
            if change.percent is not None:
                session.set_volume(change.percent)
            session.set_muted(change.muted)
            return True
        return self._try(work) is not None

    def close(self) -> None:
        with self._lock:
            session, self._tv, self._session = self._session, None, None
        if session is not None:              # a despedida espera a rede
            threading.Thread(target=session.close, name="fastpad-tv-close", daemon=True).start()

    def _try(self, work):
        module = self._module or tvs.paired()
        tv = module.known() if module is not None else None
        if tv is None or tv == self._denied:
            return None
        with self._lock:
            old = self._session if tv != self._tv else None
            if self._session is None or old is not None:
                self._tv, self._session = tv, module.session(tv)
            session = self._session
        if old is not None:
            old.close()
        try:
            return work(session)
        except NotAuthorized as exc:
            LOG.info("The TV refused the key; the bars wait for a new pairing: %s", exc)
            self._denied = tv
            return None
        except TvError as exc:
            LOG.debug("TV level: %s", exc)
            return None
