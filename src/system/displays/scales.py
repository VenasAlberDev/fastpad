"""A última escala de cada monitor em cada resolução, e a última resolução que foi dele, guardadas em arquivo: o Muffin esquece
as de uma tela desligada ou duplicada."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass, replace

import paths

from .rules import DisplayState, extended_apart, own_modes, own_scales, shape

LOG = logging.getLogger("fastpad.displays")


def load() -> dict:
    """{(aparelho, (largura, altura)): escala}; vazio sem o arquivo ou com ele ilegível."""
    return _load_scales(paths.display_scales_file())


@dataclass(frozen=True)
class Memory:
    """O que se sabe das escalas num momento: a de cada tela sozinha e, com uma por tela, a que a pessoa quis em Estender."""
    alone: dict
    extended: dict

    def of(self, state: DisplayState) -> dict:
        """As que valem com as telas assim. Em Estender, a tela sem uma escolhida segue a dela sozinha."""
        return {**self.alone, **self.extended} if extended_apart(state) else self.alone


def memory() -> Memory:
    return Memory(load(), _load_scales(paths.display_extend_scales_file()))


def _load_scales(source) -> dict:
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
        return {(identity, tuple(int(side) for side in size.split("x"))): float(scale)
                for identity, sizes in raw.items() for size, scale in sizes.items()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _load_modes() -> dict[str, str]:
    """{aparelho: id do modo}; vazio sem o arquivo ou com ele ilegível."""
    try:
        raw = json.loads(paths.display_modes_file().read_text(encoding="utf-8"))
        return {identity: mode_id for identity, mode_id in raw.items() if isinstance(mode_id, str)}
    except (OSError, ValueError, AttributeError):
        return {}


def _save(target, raw: dict) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as output:
            json.dump(raw, output, ensure_ascii=False, indent=1)
        os.replace(temporary, target)
    except OSError:
        os.unlink(temporary)
        raise


def _by_size(known: dict) -> dict:
    raw: dict[str, dict[str, float]] = {}
    for (identity, (width, height)), scale in known.items():
        raw.setdefault(identity, {})[f"{width}x{height}"] = scale
    return raw


def lost(state: DisplayState) -> dict:
    """As escalas certas, se alguma nas telas não é a que se conhece; vazio se todas são."""
    known, seen = memory().of(state), own_scales(state)
    return {**seen, **known} if any(known.get(key, scale) != scale for key, scale in seen.items()) else {}


def _wanted_extended(state: DisplayState, known: Memory, chosen: bool, before: dict) -> dict:
    """As escalas de Estender que são da pessoa: as de uma troca que ela manteve, e a que mudou sozinha. A que veio junto com a troca
    das telas é a que o Cinnamon sugeriu, e a igual à da tela sozinha continua a seguir essa."""
    if not extended_apart(state):
        return {}
    now = known.of(state)
    return {key: scale for key, scale in own_scales(state).items()
            if chosen and (key in known.extended or known.alone.get(key) != scale)
            or before.get(key, scale) != scale and now.get(key) != scale}


def remember(state: DisplayState, learn: bool = True, chosen: bool = False, before: dict | None = None) -> DisplayState:
    """Guarda as escalas e as resoluções em uso e devolve o estado com todas as que já se conhecem. Sem `learn`, só devolve:
    uma troca em prova pode não ser mantida. `chosen`: a pessoa manteve esta troca no FastPad; `before`: as escalas da leitura
    anterior, se as telas acesas são as mesmas."""
    found, modes_before = memory(), _load_modes()
    if not learn:
        return replace(state, remembered=found.alone, last_modes=modes_before, extended=found.extended)
    extended = {**found.extended, **_wanted_extended(state, found, chosen, before or {})}
    known, modes = {**found.alone, **({} if extended_apart(state) else own_scales(state))}, {**modes_before, **own_modes(state)}
    try:
        if known != found.alone:
            _save(paths.display_scales_file(), _by_size(known))
        if extended != found.extended:
            _save(paths.display_extend_scales_file(), _by_size(extended))
        if modes != modes_before:
            _save(paths.display_modes_file(), modes)
    except OSError as exc:
        LOG.warning("Could not save the scale and the resolution of the monitors: %s", exc)
    return replace(state, remembered=known, last_modes=modes, extended=extended)


class Learner:
    """Para uma janela: guarda o que está nas telas, menos a escala que se perdeu numa troca feita por outro programa. Quem a põe de
    volta é o serviço (`automation.py`); até lá, ela não é escolha de ninguém."""

    def __init__(self):
        self._shape = self._wrong = None
        self._scales: dict = {}              # as da leitura anterior

    def take(self, state: DisplayState, learn: bool, chosen: bool = False) -> DisplayState:
        """`chosen`: a troca foi feita nesta janela, e mantida."""
        if not learn:
            return remember(state, learn=False)
        before, self._shape = self._shape, shape(state.layout)
        if chosen:
            self._wrong = None
        elif before not in (None, self._shape):
            self._wrong = own_scales(state) if lost(state) else None
        scales, self._scales = self._scales, own_scales(state)
        if self._scales != self._wrong:
            self._wrong = None               # as telas já saíram dela: se voltar, é a pessoa que a quer
        return remember(state, self._wrong is None, chosen, scales if before == self._shape else None)

    def undone(self) -> None:
        """Uma troca desta janela foi desfeita: a escala com que as telas voltam pode ter se perdido, como na troca de outro programa."""
        self._shape = ()


def forget() -> None:
    """Valem de novo as escalas que o Muffin sugere e as resoluções preferidas."""
    for path in (paths.display_scales_file(), paths.display_extend_scales_file(), paths.display_modes_file()):
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            LOG.warning("Could not forget the scale and the resolution of the monitors: %s", exc)
