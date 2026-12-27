"""O contrato de um módulo de TV: o que o FastPad espera de qualquer marca. Nada daqui é de uma marca.

Para outra marca: uma pasta `modules/<nome>/` com um `TvModule` na porta, e uma linha em `modules/tvs.py`. O resto não muda.
Fora os que só leem arquivos (dito em cada um), tudo espera a rede: nunca na thread da interface.
"""
from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass

INPUTS = range(1, 5)                         # as entradas HDMI que se pode escolher
LIMIT_S = 60.0

# Como um preparo terminou.
DONE, TIMEOUT, CANCELLED, NOT_AUTHORIZED = "done", "timeout", "cancelled", "not-authorized"
# O que a TV mostra.
SHOWS, OTHER, OFF, SILENT, DENIED = "computer", "another app", "off", "no answer", "not paired"


class TvError(Exception):
    """Qualquer falha com a TV."""


class Unreachable(TvError):
    """Não responde: desligada, fora da rede ou caiu no meio."""


class NotAuthorized(TvError):
    """A TV não conhece a chave: falta parear."""


class Refused(TvError):
    """A TV respondeu, mas não aceitou o pedido."""


class Unsupported(TvError):
    """A TV desta marca não tem isto."""


@dataclass(frozen=True)
class Settings:
    """O que o usuário escolheu para a TV."""
    automatic: bool = False                  # preparar sozinho ao conectar
    monitor: str = ""                        # `Monitor.identity` da TV: outra TV não dispara nada
    input: int = 1                           # em que entrada está o cabo


@dataclass(frozen=True)
class Result:
    outcome: str
    seconds: float
    wakes: int                               # quantos pedidos para ligar


@dataclass(frozen=True)
class Look:
    """`SHOWS`: ligada e na entrada do computador; `OTHER`: ligada, em `app`; `OFF`: ela mesma disse que está apagada ou apagando;
    `SILENT`: não respondeu; `DENIED`: a chave não serve, e nada se sabe dela."""
    state: str
    app: str = ""


@dataclass(frozen=True)
class Volume:
    percent: int
    muted: bool
    adjustable: bool                         # False: o som sai por um aparelho que a TV não controla


class TvSession(ABC):
    """Os comandos da TV. Abre no primeiro e serve a várias threads; feche com `close` ou `with`. Toda falha é um `TvError`."""

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def elsewhere(self, number: int) -> str:
        """O que a TV mostra, para `go_back`; "" se está apagada ou já na entrada HDMI `number`."""

    @abstractmethod
    def go_back(self, where: str) -> None:
        """Volta para o que `elsewhere` disse antes; "" é a tela inicial da TV."""

    # Uma marca pode não ter a luz ou o volume: sem eles, a aba não mostra a barra.
    def light(self) -> int:
        raise Unsupported("no light")

    def set_light(self, percent: int) -> None:
        raise Unsupported("no light")

    def volume(self) -> Volume:
        raise Unsupported("no volume")

    def set_volume(self, percent: int) -> None:
        raise Unsupported("no volume")

    def set_muted(self, muted: bool) -> None:
        raise Unsupported("no volume")


class TvWatch(ABC):
    """A pergunta "o que a TV mostra?", repetida. Um só dono, numa thread só; depois de `close`, `look` recomeça."""

    @abstractmethod
    def look(self, tv, number: int) -> Look:
        """Nunca levanta `TvError`: a falha é `SILENT` ou `DENIED`."""

    @abstractmethod
    def close(self) -> None: ...


class TvPairing(ABC):
    """Um pareamento. As falhas são `TvError`; feche com `close`, de qualquer thread."""

    @abstractmethod
    def start(self) -> bool:
        """True: a TV mostra um código; False: a pessoa aceita na própria TV."""

    @abstractmethod
    def finish(self, code: str = "") -> object:
        """Manda o código, se há, espera a TV aceitar e a grava: `known()` passa a dizê-la."""

    @abstractmethod
    def close(self) -> None: ...


class TvModule(ABC):
    """Uma marca. A TV conhecida (`tv`) é um objeto do módulo: aqui fora só se usa o `name` dele, e se compara com outro."""

    brand = ""                               # nome próprio, para os textos
    code_length = 0                          # algarismos do código que a TV mostra ao parear
    copy_from = ""                           # o programa de que se pode copiar a autorização; "": não há

    @abstractmethod
    def recognizes(self, vendor: str, product: str, name: str) -> bool:
        """O monitor é uma TV desta marca? Pelo que ele diz no HDMI."""

    # --- só leem ou gravam arquivos
    @abstractmethod
    def known(self):
        """A TV pareada, ou None."""

    @abstractmethod
    def load_settings(self) -> Settings: ...

    @abstractmethod
    def save_settings(self, settings: Settings) -> None:
        """`OSError` se não deu."""

    def can_copy(self) -> bool:
        return False

    def copy(self) -> bool:
        """Copia a autorização de `copy_from`; False: não havia o que copiar."""
        return False

    # --- esperam a rede
    @abstractmethod
    def find(self) -> tuple[str, ...]:
        """Os endereços das TVs desta marca na rede."""

    @abstractmethod
    def pairing(self, host: str) -> TvPairing: ...

    @abstractmethod
    def prepare(self, tv, number: int, *, cancelled: threading.Event, limit: float = LIMIT_S) -> Result:
        """Liga a TV, se preciso, e espera até ela mostrar a entrada HDMI `number`. `cancelled` interrompe."""

    @abstractmethod
    def watch(self) -> TvWatch: ...

    @abstractmethod
    def session(self, tv) -> TvSession: ...
