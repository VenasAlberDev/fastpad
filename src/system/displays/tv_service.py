"""O que as configurações leem e pedem da TV, sem GTK: a TV conhecida, o pareamento e a escolha gravada.

O que espera a rede roda em threads; as respostas chegam por `call_soon`, na thread da janela.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Callable

from modules import tvs
from modules.tv_contract import NotAuthorized, Refused, Settings, TvError, TvModule, TvPairing
from .rules import DisplayState

LOG = logging.getLogger("fastpad.displays")

REFUSED, FAILED = "refused", "failed"        # a TV respondeu que não; ou não respondeu, ou não há rede


@dataclass(frozen=True)
class TvState:
    paired: bool
    name: str
    settings: Settings
    can_copy: bool                           # `copy_from` já tem uma autorização
    brand: str = ""                          # daqui para baixo, "" sem TV nenhuma, pareada ou conectada
    copy_from: str = ""
    code_length: int = 0
    connected: str = ""                      # o `Monitor.identity` da TV desta marca, se está conectada


class TvService:
    """`call_soon(função)` a roda na thread da janela. Um pareamento por vez; `cancel` esquece o que está em andamento.
    `read` escolhe a TV, pelas telas de agora, e os outros pedidos são para ela."""

    def __init__(self, call_soon: Callable[[Callable[[], None]], object]):
        self._call_soon = call_soon
        self._module: TvModule | None = None
        self._pairing: TvPairing | None = None
        self._turn = 0                       # muda a cada `cancel`: a resposta de antes já não interessa

    def read(self, state: DisplayState | None) -> TvState:
        monitors = state.monitors if state is not None else ()
        module = self._module = tvs.choose(monitors)
        if module is None:
            return TvState(False, "", Settings(), False)
        tv = module.known()
        return TvState(tv is not None, tv.name if tv is not None else "", module.load_settings(), module.can_copy(),
                       module.brand, module.copy_from, module.code_length, tvs.connected(module, monitors))

    def save(self, settings: Settings) -> str:
        """O erro, ou ""."""
        try:
            self._module.save_settings(settings)
        except OSError as exc:
            return exc.strerror or str(exc)
        return ""

    def copy(self) -> bool:
        """Copia a autorização do programa `copy_from`; False: não havia o que copiar."""
        try:
            return self._module.copy()
        except OSError as exc:
            LOG.warning("Could not copy the authorization of %s: %s", self._module.copy_from, exc)
            return False

    def find(self, on_done: Callable[[list[str], str], None]) -> None:
        """`on_done(endereços, erro)`; o erro, aqui e abaixo, é `REFUSED`, `FAILED` ou ""."""
        module = self._module
        self._run(lambda: list(module.find()), lambda found, error: on_done(found or [], error))

    def start_pairing(self, host: str, on_done: Callable[[bool, str], None]) -> None:
        """`on_done(a TV mostra um código, erro)`; sem código, a pessoa aceita na própria TV."""
        pairing = self._pairing = self._module.pairing(host)
        self._run(pairing.start, lambda code, error: on_done(bool(code), error), pairing)

    def finish_pairing(self, code: str, on_done: Callable[[str], None]) -> None:
        """`on_done(erro)`, sem erro se a TV ficou pareada."""
        pairing = self._pairing
        self._run(lambda: pairing.finish(code), lambda _tv, error: on_done(error), pairing)

    def cancel(self) -> None:
        self._turn += 1
        pairing, self._pairing = self._pairing, None
        if pairing is not None:              # a despedida também espera a rede
            threading.Thread(target=pairing.close, name="fastpad-tv-close", daemon=True).start()

    close = cancel

    def _run(self, work, on_done, pairing=None) -> None:
        turn = self._turn

        def run():
            result, error = None, ""
            try:
                result = work()
            except (TvError, OSError) as exc:
                LOG.warning("TV: %s", exc)
                error = REFUSED if isinstance(exc, (Refused, NotAuthorized)) else FAILED
            if turn != self._turn and pairing is not None:
                pairing.close()              # abriu depois do cancelamento

            def answer():
                if turn == self._turn:
                    on_done(result, error)
                return False                 # um idle do GLib roda uma vez só
            self._call_soon(answer)
        threading.Thread(target=run, name="fastpad-tv-work", daemon=True).start()
