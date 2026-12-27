"""Regras puras dos monitores: o que cada tela aceita e como fica o conjunto em cada modo.

Um `Layout` é o conjunto inteiro, como o Muffin o recebe: cada `Placement` é uma área da mesa, com uma tela ou, no
modo duplicado, várias. Nada aqui fala com o sistema.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

ONLY, EXTEND, DUPLICATE = "only", "extend", "duplicate"

# `layout-mode` do Muffin: em pixels da tela (2), divididos pela escala (1) ou, com uma escala por tela no X11 (3), divididos por ela
# e multiplicados pela maior do conjunto, arredondada para cima: a mesa inteira é desenhada nessa e reduzida em cada tela.
LAYOUT_LOGICAL, LAYOUT_PHYSICAL, LAYOUT_ENLARGED = 1, 2, 3

Size = tuple[int, int]
NO_BUILT_IN = "there is no built-in screen"


class LayoutError(ValueError):
    """O conjunto pedido não existe nestas telas."""


@dataclass(frozen=True)
class Mode:
    id: str
    width: int
    height: int
    rate: float
    preferred: bool = False
    interlaced: bool = False
    scale: float = 1.0                       # a que o Muffin sugere para este modo
    scales: tuple[float, ...] = (1.0,)

    @property
    def size(self) -> Size:
        return self.width, self.height


@dataclass(frozen=True)
class Monitor:
    connector: str
    vendor: str
    product: str
    serial: str
    name: str
    modes: tuple[Mode, ...]
    builtin: bool = False
    current_mode: str | None = None          # None: desligado

    @property
    def identity(self) -> str:
        """O próprio aparelho, em qualquer porta."""
        return "|".join((self.vendor, self.product, self.serial))

    def mode(self, mode_id: str | None) -> Mode | None:
        return next((mode for mode in self.modes if mode.id == mode_id), None)


@dataclass(frozen=True)
class Placement:
    x: int
    y: int
    scale: float
    transform: int
    primary: bool
    outputs: tuple[tuple[str, str], ...]     # (porta, id do modo)

    @property
    def connectors(self) -> tuple[str, ...]:
        return tuple(connector for connector, _mode in self.outputs)


Layout = tuple[Placement, ...]


@dataclass(frozen=True)
class DisplayState:
    serial: int                              # muda a cada troca; o Muffin recusa um pedido com um antigo
    monitors: tuple[Monitor, ...]
    layout: Layout
    layout_mode: int = LAYOUT_PHYSICAL
    same_scale: bool = True                  # todas as telas têm de usar a mesma escala
    remembered: dict = field(default_factory=dict, compare=False)    # {(aparelho, resolução): última escala que foi dela}
    extended: dict = field(default_factory=dict, compare=False)      # idem, só a que a pessoa quis em Estender, com uma por tela
    last_modes: dict = field(default_factory=dict, compare=False)    # {aparelho: id do último modo que foi dele}

    def monitor(self, connector: str | None) -> Monitor | None:
        return next((each for each in self.monitors if each.connector == connector), None)

    def placement(self, connector: str) -> Placement | None:
        return next((each for each in self.layout if connector in each.connectors), None)

    @property
    def primary(self) -> str | None:
        """A porta da tela principal (no modo duplicado, a primeira do conjunto)."""
        return next((each.connectors[0] for each in self.layout if each.primary), None)


@dataclass(frozen=True)
class Arrangement:
    """O modo escolhido: `only` com a porta da tela que fica, `extend` ou `duplicate`."""
    kind: str
    connector: str | None = None


# --- o que cada tela aceita ------------------------------------------------------------------------
def _usable(monitor: Monitor) -> list[Mode]:
    return [mode for mode in monitor.modes if not mode.interlaced]


def sizes(monitor: Monitor) -> list[Size]:
    """Resoluções sem repetir, da maior para a menor."""
    return sorted({mode.size for mode in _usable(monitor)}, key=lambda size: (size[0] * size[1], size), reverse=True)


def rates(monitor: Monitor, size: Size) -> list[Mode]:
    """Um modo por taxa nessa resolução, da maior para a menor. Taxas que apareceriam iguais (144,0034 e 144,0032) são
    uma só: fica a que está em uso, depois a preferida, depois a primeira que o Muffin listou."""
    kept: dict[float, Mode] = {}
    order = {mode.id: index for index, mode in enumerate(monitor.modes)}
    ranked = sorted((mode for mode in _usable(monitor) if mode.size == size),
                    key=lambda mode: (mode.id != monitor.current_mode, not mode.preferred, order[mode.id]))
    for mode in ranked:
        kept.setdefault(round(mode.rate, 2), mode)
    return sorted(kept.values(), key=lambda mode: mode.rate, reverse=True)


def common_sizes(monitors: tuple[Monitor, ...]) -> list[Size]:
    """Resoluções que todas as telas têm, para duplicar."""
    if not monitors:
        return []
    shared = set.intersection(*(set(sizes(monitor)) for monitor in monitors))
    return [size for size in sizes(monitors[0]) if size in shared]


def default_mode(monitor: Monitor) -> Mode:
    """O modo em uso; numa tela desligada, o preferido dela."""
    usable = _usable(monitor) or list(monitor.modes)
    if not usable:
        raise LayoutError(f"{monitor.connector} has no modes")
    return monitor.mode(monitor.current_mode) or next((mode for mode in usable if mode.preferred), usable[0])


def _closest_rate(monitor: Monitor, size: Size, rate: float | None) -> Mode:
    options = rates(monitor, size)
    if not options:
        raise LayoutError(f"{monitor.connector} has no {size[0]}x{size[1]}")
    return options[0] if rate is None else min(options, key=lambda mode: abs(mode.rate - rate))


def mode_for_size(monitor: Monitor, size: Size, near: float | None = None) -> Mode:
    """O modo ao trocar só a resolução: a taxa mais próxima de `near` (a atual), ou a maior."""
    return _closest_rate(monitor, size, near)


# --- os modos do conjunto --------------------------------------------------------------------------
def arrangements(state: DisplayState) -> list[Arrangement]:
    """Os modos que estas telas permitem, na ordem em que aparecem. Com uma tela só, não há o que escolher."""
    if len(state.monitors) < 2:
        return []
    found = [Arrangement(ONLY, monitor.connector) for monitor in ordered(state)]
    found.append(Arrangement(EXTEND))
    if common_sizes(state.monitors):
        found.append(Arrangement(DUPLICATE))
    return found


def ordered(state: DisplayState) -> tuple[Monitor, ...]:
    """A tela embutida primeiro, depois as outras pela porta."""
    return tuple(sorted(state.monitors, key=lambda monitor: (not monitor.builtin, monitor.connector)))


def current_arrangement(state: DisplayState) -> Arrangement | None:
    """O modo em uso; None se for um conjunto que a aba não monta (parte duplicada, parte estendida)."""
    active = [connector for placement in state.layout for connector in placement.connectors]
    if len(active) == 1:
        return Arrangement(ONLY, active[0])
    if len(active) != len(state.monitors):
        return None
    if len(state.layout) == 1:
        return Arrangement(DUPLICATE)
    return Arrangement(EXTEND) if len(state.layout) == len(active) else None


def extended_apart(state: DisplayState) -> bool:
    """Lado a lado, com uma escala por tela: cada uma tem aí uma escala que não é a dela sozinha."""
    return not state.same_scale and len(state.layout) > 1


def _is_own(state: DisplayState, placement: Placement) -> bool:
    return len(placement.outputs) == 1 and (placement.primary or not state.same_scale)


def own_scales(state: DisplayState) -> dict[tuple[str, Size], float]:
    """{(aparelho, resolução): escala} das telas cuja escala é mesmo delas; estendida com a mesma escala da principal, a tela
    só acompanha as outras. A de telas duplicadas é do conjunto."""
    found = {}
    for placement in state.layout:
        if len(placement.outputs) > 1:
            mirrored = _mirrored(state, placement)
            if mirrored:
                found[mirrored] = placement.scale
        elif _is_own(state, placement):
            connector, mode_id = placement.outputs[0]
            monitor = state.monitor(connector)
            mode = monitor.mode(mode_id) if monitor else None
            if mode is not None:
                found[monitor.identity, mode.size] = placement.scale
    return found


def _mirrored(state: DisplayState, placement: Placement) -> tuple[str, Size] | None:
    """(o conjunto de aparelhos duplicados, resolução), como em `own_scales`; None se um deles não se conhece."""
    monitors = [state.monitor(connector) for connector, _mode in placement.outputs]
    modes = [monitor and monitor.mode(mode_id) for monitor, (_connector, mode_id) in zip(monitors, placement.outputs)]
    if None in modes:
        return None
    return "+".join(sorted(monitor.identity for monitor in monitors)), modes[0].size


def shape(layout: Layout) -> frozenset:
    """As telas acesas, em que resolução, e quais estão duplicadas, sem a escala: ela escolhida sozinha é da pessoa; mudada
    junto com isto por outro programa, pode ter se perdido no caminho."""
    return frozenset(frozenset(each.outputs) for each in layout)


def own_modes(state: DisplayState) -> dict[str, str]:
    """{aparelho: id do modo} das telas ligadas sem duplicar: duplicada, a resolução é a que serve a todas."""
    return {state.monitor(connector).identity: mode_id for placement in state.layout if len(placement.outputs) == 1
            for connector, mode_id in placement.outputs if state.monitor(connector)}


def _scale(state: DisplayState, monitor: Monitor, mode: Mode, scales: dict[str, float], free: bool = False) -> float:
    """A escolhida; senão, a que a tela usa, ou usou por último, nessa resolução; senão, a que o Muffin sugere. `free`: estendida, com
    uma escala por tela: a última que a pessoa quis assim; senão, a da tela sozinha; senão, 100%, e não a que o Muffin sugere."""
    key = monitor.identity, mode.size
    placed, current = state.placement(monitor.connector), monitor.mode(monitor.current_mode)
    if placed and current and current.size == mode.size and _is_own(state, placed):
        known = placed.scale                 # pela porta: duas telas iguais podem dar a mesma identidade
        if free != extended_apart(state):    # a que está nela é a do outro jeito
            known = (state.extended if free else state.remembered).get(key, known)
    elif free:
        known = state.extended.get(key, state.remembered.get(key, 1.0))
    else:
        known = state.remembered.get(key, mode.scale)
    return _allowed(scales.get(monitor.connector, known), (mode,))


def scale_options(state: DisplayState, layout: Layout, connector: str) -> list[float]:
    """As escalas que essa tela aceita no conjunto; com uma só para todas, as que todas aceitam."""
    placements = [each for each in layout if state.same_scale or connector in each.connectors]
    modes = [state.monitor(name).mode(mode_id) for each in placements for name, mode_id in each.outputs]
    return sorted(set.intersection(*(set(mode.scales or (1.0,)) for mode in modes))) if modes else []


def _allowed(wanted: float, modes: tuple[Mode, ...]) -> float:
    """A maior escala que todos os modos aceitam sem passar de `wanted`."""
    shared = set.intersection(*(set(mode.scales or (1.0,)) for mode in modes))
    below = [scale for scale in shared if scale <= wanted + 0.001]
    return max(below) if below else 1.0


def enlarged(layout: Layout) -> int:
    """No `LAYOUT_ENLARGED`, a escala em que a mesa inteira é desenhada."""
    return math.ceil(max(each.scale for each in layout))


def _width(state: DisplayState, placement: Placement, largest: float) -> int:
    return _area(state, placement, largest)[0]


def _area(state: DisplayState, placement: Placement, largest: float) -> Size:
    """Quanto a tela ocupa na mesa (de lado, os lados do modo se trocam). `largest`: a maior escala do conjunto."""
    connector, mode_id = placement.outputs[0]
    mode = state.monitor(connector).mode(mode_id)
    width, height = (mode.height, mode.width) if placement.transform % 2 else mode.size
    if state.layout_mode == LAYOUT_PHYSICAL:
        return width, height
    ratio = (math.ceil(largest) if state.layout_mode == LAYOUT_ENLARGED else 1) / placement.scale
    return round(width * ratio), round(height * ratio)


def _transform(state: DisplayState, connector: str) -> int:
    placed = state.placement(connector)
    return placed.transform if placed else 0


def build(state: DisplayState, arrangement: Arrangement, primary: str | None = None,
          chosen: dict[str, str] | None = None, scales: dict[str, float] | None = None) -> Layout:
    """O conjunto para esse modo. `chosen`: id do modo escolhido em cada porta; as outras ficam como estão (ou, se
    desligadas, com o preferido). `primary`: a porta da principal (padrão: a atual, se continuar ligada). `scales`: a
    escala escolhida em cada porta; se todas têm de usar a mesma, vale a da principal.

    LayoutError se o pedido não couber nestas telas."""
    chosen, scales = chosen or {}, scales or {}
    monitors = ordered(state)
    if arrangement.kind == ONLY:
        monitor = state.monitor(arrangement.connector)
        if monitor is None:
            raise LayoutError(f"{arrangement.connector} is not connected")
        mode = _chosen_mode(state, monitor, chosen)
        return (Placement(0, 0, _scale(state, monitor, mode, scales), _transform(state, monitor.connector), True,
                          ((monitor.connector, mode.id),)),)
    if len(monitors) < 2:
        raise LayoutError("only one monitor is connected")
    if primary is None or state.monitor(primary) is None:
        primary = state.primary or monitors[0].connector
    if arrangement.kind == DUPLICATE:
        return _duplicate(state, monitors, primary, chosen, scales)
    if arrangement.kind == EXTEND:
        return _extend(state, monitors, primary, chosen, scales)
    raise LayoutError(f"unknown arrangement {arrangement.kind}")


def original(state: DisplayState) -> Layout:
    """Só a tela embutida, na resolução preferida, na escala que o Muffin sugere e sem giro. LayoutError sem ela."""
    monitor = next((each for each in state.monitors if each.builtin), None)
    if monitor is None:
        raise LayoutError(NO_BUILT_IN)
    usable = _usable(monitor)
    mode = next((each for each in usable if each.preferred), None) or default_mode(monitor)
    return (Placement(0, 0, _allowed(mode.scale, (mode,)), 0, True, ((monitor.connector, mode.id),)),)


def _chosen_mode(state: DisplayState, monitor: Monitor, chosen: dict[str, str]) -> Mode:
    """O escolhido; senão, o em uso. Uma tela desligada ou duplicada volta ao último que foi dela."""
    if monitor.connector not in chosen:
        placed = state.placement(monitor.connector)
        last = monitor.mode(state.last_modes.get(monitor.identity))
        return last if last and (placed is None or len(placed.outputs) > 1) else default_mode(monitor)
    mode = monitor.mode(chosen[monitor.connector])
    if mode is None:
        raise LayoutError(f"{monitor.connector} has no mode {chosen[monitor.connector]}")
    return mode


def _duplicate(state, monitors, primary, chosen, scales) -> Layout:
    shared = common_sizes(monitors)
    if not shared:
        raise LayoutError("the monitors have no resolution in common")
    picked = {monitor.connector: _chosen_mode(state, monitor, chosen) for monitor in monitors if monitor.connector in chosen}
    already = current_arrangement(state) == Arrangement(DUPLICATE)
    asked = {mode.size for mode in picked.values()}
    if len(asked) > 1 or asked - set(shared):
        raise LayoutError("duplicated monitors need the same resolution")
    if asked:
        size = asked.pop()
    elif already:
        size = default_mode(monitors[0]).size
    else:
        size = shared[0]
    modes = {}
    for monitor in monitors:
        current = monitor.mode(monitor.current_mode)
        modes[monitor.connector] = picked.get(monitor.connector) or (
            current if current and current.size == size else _closest_rate(monitor, size, None))
    # A escala de uma tela sozinha não serve: a da TV em 4K deixaria tudo enorme na resolução comum às duas.
    wanted = min(mode.scale for mode in modes.values())
    if already and size == default_mode(monitors[0]).size:
        wanted = state.layout[0].scale
    wanted = scales.get(primary, wanted)
    turns = {_transform(state, monitor.connector) for monitor in monitors}
    outputs = sorted(monitors, key=lambda monitor: monitor.connector != primary)
    return (Placement(0, 0, _allowed(wanted, tuple(modes.values())), turns.pop() if len(turns) == 1 else 0, True,
                      tuple((monitor.connector, modes[monitor.connector].id) for monitor in outputs)),)


def _extend(state, monitors, primary, chosen, scales) -> Layout:
    modes = {monitor.connector: _chosen_mode(state, monitor, chosen) for monitor in monitors}
    already = current_arrangement(state) == Arrangement(EXTEND)
    if already:                              # quem já estendeu mantém a ordem das telas
        monitors = tuple(sorted(monitors, key=lambda each: (state.placement(each.connector).x,
                                                            state.placement(each.connector).y)))
    scales = {monitor.connector: _scale(state, monitor, modes[monitor.connector], scales, not state.same_scale) for monitor in monitors}
    if state.same_scale:
        scales = dict.fromkeys(scales, _allowed(scales[primary], tuple(modes.values())))
    placements = _side_by_side(state, [Placement(0, 0, scales[each.connector], _transform(state, each.connector),
                                                 each.connector == primary, ((each.connector, modes[each.connector].id),))
                                       for each in monitors])
    if already and all(_same_area(state, placement) for placement in placements):
        # Nada mudou de tamanho: fica onde a pessoa pôs, inclusive uma acima da outra.
        kept = tuple(replace(each, x=state.placement(each.connectors[0]).x, y=state.placement(each.connectors[0]).y)
                     for each in placements)
        if _joined(state, kept):
            return kept
    elif already:
        old = tuple(state.placement(each.connectors[0]) for each in placements)
        return _rearranged(state, old, state, placements)
    return placements


def _side_by_side(state: DisplayState, placements) -> Layout:
    """As mesmas telas, uma ao lado da outra nessa ordem."""
    placed, x, largest = [], 0, max(each.scale for each in placements)
    for each in placements:
        placed.append(replace(each, x=x, y=0))
        x += _width(state, each, largest)
    return tuple(placed)


def _rearranged(before: DisplayState, old: Layout, now: DisplayState, new: Layout) -> Layout:
    """`new`, na mesma ordem de `old`, com a vizinhança que as telas tinham nele. Se uma ficaria solta ou sobre outra, o que o Muffin
    recusa, lado a lado: o conjunto de outro programa pode já vir com um vão."""
    was = [_area(before, each, max(other.scale for other in old)) for each in old]
    size = [_area(now, each, max(other.scale for other in new)) for each in new]
    x = _moved([(each.x, a[0], b[0]) for each, a, b in zip(old, was, size)])
    y = _moved([(each.y, a[1], b[1]) for each, a, b in zip(old, was, size)])
    moved = tuple(replace(each, x=left, y=top) for each, left, top in zip(new, x, y))
    if len(moved) == 1 or _joined(now, moved):
        return moved
    beside = _side_by_side(now, sorted(moved, key=lambda each: next((was.x, was.y) for was in old if was.connectors == each.connectors)))
    return tuple(next(each for each in beside if each.connectors == one.connectors) for one in new)


def _joined(state: DisplayState, layout: Layout) -> bool:
    """Nenhuma tela sobre outra, e cada uma encostada em alguma."""
    largest = max(each.scale for each in layout)
    boxes = [(each.x, each.y, each.x + width, each.y + height) for each in layout
             for width, height in (_area(state, each, largest),)]

    def shared(a, b):
        return min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    pairs = [[shared(a, b) for b in boxes if b is not a] for a in boxes]
    return all(not any(x > 0 and y > 0 for x, y in each) and any(min(x, y) == 0 and max(x, y) > 0 for x, y in each)
               for each in pairs)


def carried(before: DisplayState, now: DisplayState, wanted: dict[str, float] | None = None) -> Layout:
    """O conjunto de `before` como se monta em `now`, que conta as posições e aceita as escalas de outro jeito: as mesmas
    telas, resoluções e vizinhança, com a escala mais próxima da de antes, ou da de `wanted`, por porta. LayoutError se uma
    delas não está mais ali."""
    modes = {}
    for placement in before.layout:
        found = tuple(now.monitor(name) and now.monitor(name).mode(mode_id) for name, mode_id in placement.outputs)
        if None in found:
            raise LayoutError(f"{placement.connectors[0]} is not connected")
        modes[placement.connectors] = found
    asked = {each.connectors: (wanted or {}).get(each.connectors[0], each.scale) for each in before.layout}
    scales = {connectors: _allowed(scale, modes[connectors]) for connectors, scale in asked.items()}
    if now.same_scale:
        main = next(each.connectors for each in before.layout if each.primary)
        scales = dict.fromkeys(scales, _allowed(asked[main], sum(modes.values(), ())))
    placed = [replace(each, scale=scales[each.connectors]) for each in before.layout]
    return _rearranged(before, before.layout, now, tuple(placed))


def with_known_scales(state: DisplayState, known: dict[tuple[str, Size], float]) -> Layout:
    """O conjunto de agora com a última escala de cada tela nessa resolução. Duplicadas, a que o conjunto teve; se nunca se viu,
    a sugerida para a resolução delas, como ao escolher Duplicar."""
    wanted = {}
    for placement in state.layout:
        connector, mode_id = placement.outputs[0]
        monitor = state.monitor(connector)
        mode = monitor.mode(mode_id) if monitor else None
        if len(placement.outputs) > 1:
            mirrored = _mirrored(state, placement)
            if mirrored:
                wanted[connector] = known.get(mirrored, min(state.monitor(name).mode(each).scale for name, each in placement.outputs))
        elif mode is not None and (monitor.identity, mode.size) in known:
            wanted[connector] = known[monitor.identity, mode.size]
    return carried(state, state, wanted)


def _moved(spans: list[tuple[int, int, int]]) -> list[int]:
    """Num eixo, onde cada tela começa depois de mudarem os tamanhos: `(início, tamanho de antes, tamanho de agora)`. Quem
    encostava no fim de outra continua encostada; quem começava dentro de outra, no mesmo ponto dela."""
    starts: dict[int, int] = {}
    for index in sorted(range(len(spans)), key=lambda each: spans[each][0]):
        start, found = spans[index][0], []
        for other in starts:
            before, old, new = spans[other]
            if before <= start <= before + old:
                found.append(starts[other] + round((start - before) * new / old))
        starts[index] = max(found, default=0)
    return [starts[index] for index in range(len(spans))]


def _same_area(state: DisplayState, placement: Placement) -> bool:
    connector, mode_id = placement.outputs[0]
    monitor, before = state.monitor(connector), state.placement(connector)
    return monitor.mode(mode_id).size == default_mode(monitor).size and before.scale == placement.scale


def _normal(layout: Layout) -> set:
    return {(each.x, each.y, each.scale, each.transform, each.primary, frozenset(each.outputs)) for each in layout}


def same_layout(first: Layout, second: Layout) -> bool:
    """Mesmo resultado na tela, em qualquer ordem da lista."""
    return _normal(first) == _normal(second)
