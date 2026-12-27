"""O que a pessoa está escolhendo para as telas, sem GTK: a aba Tela e som mostra isto e o muda por aqui."""
from __future__ import annotations

from i18n import _
from system.displays import rules
from system.displays.rules import DUPLICATE, EXTEND, ONLY, Arrangement, DisplayState, LayoutError, Mode, Monitor


def rate_text(rate: float) -> str:
    return _("{rate} Hz").format(rate=f"{rate:.2f}".rstrip("0").rstrip("."))


def size_text(size) -> str:
    return f"{size[0]} × {size[1]}"


def scale_text(scale: float) -> str:
    return f"{round(scale * 100)}%"


class DisplayChoice:
    """`take(estado)` a cada leitura; os `choose_…` mudam a escolha. Depois de cada um, os campos trazem o que mostrar."""

    def __init__(self):
        self.state: DisplayState | None = None
        self.arrangement: Arrangement | None = None          # None: um conjunto que não se monta aqui, só se mostra
        self.editing: str | None = None                      # a porta da tela cuja resolução aparece
        self.target = None                                   # o conjunto que "Aplicar" pede
        self.impossible = False                              # as telas não aceitam o que foi escolhido
        self.tv_away: str | None = None                      # a porta da TV que está apagada ou noutro aplicativo
        self.provisional = False                             # as telas só ficam assim até a TV mostrar o computador
        self._primary: str | None = None
        self._chosen: dict[str, str] = {}                    # {porta: id do modo}
        self._scales: dict[str, float] = {}                  # {porta: escala escolhida}
        self._refresh()

    # --- do sistema
    def take(self, state: DisplayState | None) -> bool:
        """O estado de agora. True se as telas mudaram: a escolha antiga, que pode nem existir mais, deu lugar ao que está em uso."""
        before, self.state = self.state, state
        changed = state is not None and (before is None or (before.monitors, before.layout) != (state.monitors, state.layout))
        if changed:
            self.arrangement, self._primary = rules.current_arrangement(state), state.primary
            self._chosen, self._scales = {}, {}
            if self.editing not in self.active():
                self.editing = self._primary
        self._refresh()
        return changed

    def _refresh(self):
        self.target, self.impossible = None, False
        if self.state is not None and self.arrangement is not None:
            try:
                self.target = rules.build(self.state, self.arrangement, self._primary, self._chosen, self._scales)
            except LayoutError:
                self.impossible = True
        active = self.active()
        if self.editing not in active:
            self.editing = active[0] if active else None
        monitor, layout = self.monitor, self.target or (self.state.layout if self.state else ())
        self.editable = self.target is not None and monitor is not None
        mode = self._mode_of(monitor) if monitor else None
        self.sizes, self.modes = [], []
        if mode is not None:
            # Da menor para a maior: a seta da direita aumenta.
            self.sizes = sorted({mode.size, *(self._all_sizes(monitor) if self.editable else ())})
            self.modes = sorted(rules.rates(monitor, mode.size), key=lambda each: each.rate) if self.editable else [mode]
        self.size_index = self.sizes.index(mode.size) if mode else 0
        self.rate_index = next((index for index, each in enumerate(self.modes) if abs(each.rate - mode.rate) < 0.01), 0)
        self.scales, self.scale_index = self.scales_of(self.editing)

    # --- o que mostrar
    @property
    def own_scales(self) -> list[str]:
        """As telas com uma linha de escala cada uma: estendidas, se o sistema aceita uma escala em cada. Senão, a linha é uma só."""
        extended = self.target is not None and self.arrangement.kind == EXTEND
        return self.active() if extended and not self.state.same_scale else []

    def scales_of(self, connector: str | None) -> tuple[list[float], int]:
        """As escalas que essa tela aceita no conjunto, e o lugar da escolhida."""
        layout = self.target or (self.state.layout if self.state else ())
        scale = next((each.scale for each in layout if connector in each.connectors), None)
        if scale is None:
            return [], 0
        options = rules.scale_options(self.state, layout, connector) if self.target is not None else []
        scales = options if scale in options else sorted([*options, scale])
        return scales, scales.index(scale)

    @property
    def can_apply(self) -> bool:
        return self.target is not None and (self.provisional or not self.is_in_use)

    @property
    def is_in_use(self) -> bool:
        """O que foi escolhido já está nas telas. Se elas são provisórias, aplicar é ficar com elas."""
        return self.target is not None and rules.same_layout(self.target, self.state.layout)

    @property
    def monitor(self) -> Monitor | None:
        return self.state.monitor(self.editing) if self.state else None

    def arrangements(self) -> list[Arrangement]:
        return rules.arrangements(self.state) if self.state else []

    def shown_arrangements(self) -> list[Arrangement]:
        """Todos os modos, inclusive os que estas telas não permitem agora: a aba os mostra desativados."""
        found = self.arrangements()
        if not found and self.state and self.state.monitors:
            only = Arrangement(ONLY, self.state.monitors[0].connector)
            other = Arrangement(ONLY)                        # a tela que falta
            found = [only, other] if self.state.monitors[0].builtin else [other, only]
        return found + [each for each in (Arrangement(EXTEND), Arrangement(DUPLICATE)) if found and each not in found]

    def active(self) -> list[str]:
        """As portas ligadas no modo escolhido."""
        if self.state is None:
            return []
        if self.arrangement is None:
            return [name for each in self.state.layout for name in each.connectors]
        if self.arrangement.kind == ONLY:
            return [self.arrangement.connector]
        return [monitor.connector for monitor in rules.ordered(self.state)]

    @property
    def offers_primary(self) -> bool:
        return self.editable and self.arrangement.kind == EXTEND

    @property
    def is_primary(self) -> bool:
        """A tela que se ajusta é a principal do conjunto escolhido?"""
        if self.monitor is None:
            return False
        shown = next((each.connectors[0] for each in self.target or () if each.primary), self.state.primary)
        return shown == self.editing

    def name(self, connector: str) -> str:
        """O nome da tela; com a porta se houver duas iguais."""
        monitor = self.state.monitor(connector)
        twins = [each for each in self.state.monitors if each.name == monitor.name]
        return monitor.name if len(twins) == 1 else f"{monitor.name} ({connector})"

    @property
    def in_use(self) -> Arrangement | None:
        """O modo em que as telas estão agora, seja qual for o escolhido."""
        return rules.current_arrangement(self.state) if self.state else None

    def wakes_tv(self, option: Arrangement | None) -> bool:
        """Este modo usa a TV, que agora não mostra o computador? Pode ser escolhido: aplicar a liga."""
        if self.tv_away is None or option is None or option not in self.arrangements():
            return False
        return option.kind != ONLY or option.connector == self.tv_away

    def mode_text(self, option: Arrangement) -> str:
        monitors = self.state.monitors
        monitor = self.state.monitor(option.connector) if option.connector else None
        if option.kind == ONLY and any(each.builtin for each in monitors):
            if monitor is not None and monitor.builtin:
                return _("Built-in screen")
            if len(monitors) <= 2:
                return _("Second screen")
        if option == Arrangement(ONLY):
            return _("Only the other")
        if option.kind == ONLY:
            return _("Only {monitor}").format(monitor=self.name(option.connector))
        return _("Duplicate") if option.kind == DUPLICATE else _("Extend")

    def mode_icon(self, option: Arrangement) -> str:
        """O desenho do modo, em `resources/icons`."""
        kind = option.kind
        if kind == ONLY:
            monitor = self.state.monitor(option.connector)
            kind = "laptop" if monitor and monitor.builtin else "external"
        return f"display-{kind}-symbolic.svg"

    def profile_name(self) -> str:
        """Curto: a tela de fora e, com mais de uma conectada, como elas ficam ("LG TV", "LG TV Estender")."""
        outside = [each for each in rules.ordered(self.state) if not each.builtin]
        kind, only = self.arrangement.kind, self.state.monitor(self.arrangement.connector)
        chosen = only if kind == ONLY and not only.builtin else outside[0] if outside else None
        if chosen is None:
            return "notebook"
        ending = {DUPLICATE: _("Duplicate"), EXTEND: _("Extend"), ONLY: "notebook" if only is not chosen else ""}[kind]
        return " ".join([*(chosen.product or chosen.name).split()[:2], ending]).strip()

    def _all_sizes(self, monitor):
        return rules.common_sizes(rules.ordered(self.state)) if self.arrangement.kind == DUPLICATE else rules.sizes(monitor)

    def _mode_of(self, monitor: Monitor) -> Mode | None:
        """O modo da tela no conjunto que seria aplicado."""
        placed = dict(output for each in self.target or () for output in each.outputs)
        return monitor.mode(placed.get(monitor.connector) or monitor.current_mode)

    # --- da pessoa
    def choose_arrangement(self, option: Arrangement):
        self.arrangement = option
        self._chosen, self._scales = {}, {}
        self._refresh()
        # A tela que se ajusta é a principal, e não a de um modo por onde só se passou.
        self.editing = next((each.connectors[0] for each in self.target or () if each.primary), self.editing)
        self._refresh()

    def choose_monitor(self, index: int):
        self.editing = self.active()[index]
        self._refresh()

    def make_primary(self):
        self._primary = self.editing
        self._refresh()

    def choose_size(self, index: int):
        size, monitor = self.sizes[index], self.monitor
        # Duplicadas, a resolução é uma só; cada tela fica com a própria taxa.
        for each in self.state.monitors if self.arrangement.kind == DUPLICATE else (monitor,):
            self._choose(each, rules.mode_for_size(each, size, self._mode_of(each).rate))
        self._refresh()

    def choose_rate(self, index: int):
        self._choose(self.monitor, self.modes[index])
        self._refresh()

    def choose_scale(self, index: int, connector: str | None = None):
        """Na tela `connector`, ou na que se ajusta. Se todas têm de usar a mesma, muda em todas."""
        connector = connector or self.editing
        together = self.state.same_scale or self.arrangement.kind == DUPLICATE
        scale = self.scales_of(connector)[0][index]
        for each in self.active() if together else [connector]:
            self._scales[each] = scale
        self._refresh()

    def _choose(self, monitor, mode):
        """Com outra resolução, a escala escolhida para a anterior não vale mais."""
        if mode.size != self._mode_of(monitor).size:
            self._scales = {}
        self._chosen[monitor.connector] = mode.id
