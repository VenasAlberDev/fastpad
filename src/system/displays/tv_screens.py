"""A TV só fica acesa enquanto mostra o computador.

Quem diz o que ela mostra é `tv_automation.py`. Apagada ou noutro aplicativo, fica só a outra tela, seja qual for o conjunto (só a
TV, Duplicar ou Estender), e o que a pessoa quer espera por ela. Se ela só parou de responder, pode ser a rede: a imagem dela nunca
é tirada, e a outra tela acende se estava apagada. Enquanto isso, as telas são provisórias: nenhuma janela as guarda como escolha
(`guard.temporary`). Encerra a espera quem as troca pelo FastPad ou apaga a TV; o Cinnamon e o autorandr, que a acendem sozinhos, não.
Vive na thread de `automation.py`, dono das telas.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import paths
from . import autorandr, guard, muffin, scales
from .rules import EXTEND, ONLY, Arrangement, DisplayState, Layout, LayoutError, build, current_arrangement, ordered
from .tv_automation import ASKING, AWAY, MUTE, SHOWS, TvView

LOG = logging.getLogger("fastpad.displays")

LID_STATES = "/proc/acpi/button/lid"
TRIES, PAUSE_S = 3, 0.5
WAKE_S = 30.0                                # desligada, a TV leva alguns segundos para mostrar o computador
DARK_S = 5.0                                 # sozinha, ela tem menos tempo: não há outra tela acesa


@dataclass(frozen=True)
class Waiting:
    """O que entra quando a TV mostrar o computador: o perfil ou, sem ele, o conjunto `dark`."""
    lit: Arrangement | None                  # as telas enquanto isso; outra coisa nelas é escolha da pessoa
    profile: str = ""
    dark: Layout = ()


def lid_closed() -> bool:
    """A tampa do notebook está fechada? A tela dele, acesa, ninguém veria."""
    try:
        return any("closed" in each.read_text(encoding="ascii") for each in Path(LID_STATES).glob("*/state"))
    except OSError:
        return False


class TvScreens:
    """`view()`: o que se sabe da TV; `enter(perfil)`: aplica o perfil, com as escalas, e diz se entrou; `pause(segundos)`: verdadeiro
    para desistir."""

    def __init__(self, view: Callable[[], TvView | None], enter: Callable[[str], bool], pause: Callable[[float], object], record=None):
        self._view, self._enter, self._pause = view, enter, pause
        self.waiting: Waiting | None = None
        self._mark = self._enter_at = None
        self._tried, self._patient_until = False, float("-inf")
        self._resumed = False                # a espera veio do serviço anterior, e o prazo dela recomeça
        self._load(record)

    # --- uma conferência
    def tried(self) -> None:
        """Houve uma troca em prova: o que ficar nas telas, se mudou, é escolha da pessoa."""
        self._tried = True

    def follow(self, state: DisplayState, now: float) -> bool:
        """Acende ou apaga o que faltar; True se mexeu nas telas."""
        view, port = self._watched(state)
        tried, self._tried = self._tried, False
        if port is None:
            self.forget()
            return False
        if self._resumed:
            self._resumed, self._enter_at = False, self._deadline(self.waiting, now)
        lit = self._lit_ports(state)
        dark, waiting = lit == {port}, self.waiting
        if waiting is not None and self._ended_by_person(state, tried, port in lit, dark):
            LOG.info("The screens were changed while waiting for the TV; leaving them")
            self.forget()
        if tried and port in lit:
            self._patient_until = now + (DARK_S if dark else WAKE_S)
        if view.answer == SHOWS or self.waiting is not None and self._late(view, now):
            if self.waiting is None:
                return False
            self._return(state)
            return True
        if port not in lit or view.answer == ASKING or not self._can_light(state):
            return False
        if now < self._patient_until:                        # acabou de ser escolhida, e ainda acorda
            return False
        if view.answer == AWAY and len(state.monitors) == 2:
            other = next(each.connector for each in state.monitors if each.connector != port)
            return self._light(state, Arrangement(ONLY, other))
        return dark and self._light(state, Arrangement(EXTEND))

    def _ended_by_person(self, state: DisplayState, tried: bool, lit: bool, dark: bool) -> bool:
        if guard.waiting_cancelled():
            return True
        if current_arrangement(state) == self.waiting.lit:
            return False
        with_tv = self.waiting.lit is None or self.waiting.lit.kind != ONLY
        return tried or not lit or with_tv and not dark

    def _late(self, view: TvView, now: float) -> bool:
        """O perfil esperava uma TV que não responde, e não deixa a outra tela apagada: entra assim mesmo."""
        return view.answer == MUTE and self._enter_at is not None and now >= self._enter_at

    def must_wait(self, state: DisplayState, profile: str) -> bool:
        """Este perfil acenderia a TV, que ainda não mostra o computador?"""
        view, port = self._watched(state)
        if port is None or view.answer == SHOWS or not self._can_light(state):
            return False
        lit = autorandr.lit(profile)
        return lit == {port} or port in lit and view.answer != ASKING and len(state.monitors) == 2

    def wait(self, state: DisplayState, profile: str, now: float) -> None:
        LOG.info("The profile %s waits for the TV to show the computer", profile)
        self._hold(Waiting(current_arrangement(state), profile))
        self._enter_at = self._deadline(self.waiting, now)

    @staticmethod
    def _deadline(waiting: Waiting, now: float) -> float | None:
        """Quando o perfil entra mesmo sem a resposta da TV; None se ele só acende a TV."""
        return now + WAKE_S if waiting.profile and len(autorandr.lit(waiting.profile)) > 1 else None

    def forget(self) -> None:
        self.waiting = self._enter_at = None
        self._resumed = False
        if self._mark is not None:
            self._mark.close()
            self._mark = None

    # --- as trocas
    def _light(self, state: DisplayState, wanted: Arrangement) -> bool:
        LOG.info("The TV does not show the computer; the screens while it does not: %s", wanted)
        before, enter_at = self.waiting, self._enter_at
        # Já à espera, quem reacendeu a TV foi o Cinnamon ou o autorandr: o que volta é o de antes.
        self._hold(Waiting(wanted, before.profile if before else "", before and before.dark or state.layout))

        def lit(now):
            return build(scales.remember(now, learn=False), wanted, primary=ordered(now)[0].connector)
        if self._change(lit):
            return True
        self.forget()
        if before is not None:
            self._hold(before)
            self._enter_at = enter_at
        return False

    def _return(self, state: DisplayState) -> None:
        LOG.info("The TV shows the computer; its screens come back")
        waiting = self.waiting
        try:
            if waiting.profile and self._enter(waiting.profile):
                return
            if waiting.dark:
                self._change(lambda _now: waiting.dark)
            else:
                guard.restore(state)         # as tentativas do perfil podem ter deixado todas ligadas
        finally:
            self.forget()

    def _change(self, make: Callable[[DisplayState], Layout]) -> bool:
        for attempt in range(1, TRIES + 1):
            try:
                now = muffin.read()
                wanted = make(now)
                muffin.apply(wanted, now.serial)
                muffin.settle(wanted, self._pause)
                return True
            except (muffin.DisplayError, LayoutError) as exc:
                LOG.warning("Could not change the screens with the TV (attempt %s of %s): %s", attempt, TRIES, exc)
            if self._pause(PAUSE_S):
                break
        return False

    # --- o que se vê
    def _watched(self, state: DisplayState) -> tuple[TvView | None, str | None]:
        view = self._view()
        port = next((each.connector for each in state.monitors if view and each.identity == view.monitor), None)
        return view, port

    @staticmethod
    def _lit_ports(state: DisplayState) -> set[str]:
        return {name for each in state.layout for name in each.connectors}

    @staticmethod
    def _can_light(state: DisplayState) -> bool:
        others = len(state.monitors) - 1
        return others > 1 or others == 1 and not (ordered(state)[0].builtin and lid_closed())

    # --- a espera, que sobrevive ao reinício do serviço
    def _hold(self, waiting: Waiting) -> None:
        self.waiting = waiting
        if self._mark is None:
            self._mark = guard.hold(paths.display_waiting_path())
            if self._mark is not None:
                self._mark.truncate(0)       # um cancelamento antigo (`guard.cancel_waiting`)

    def record(self) -> dict | None:
        found = self.waiting
        return found and {"lit": found.lit and [found.lit.kind, found.lit.connector], "profile": found.profile,
                          "dark": guard.dump_layout(found.dark)}

    def _load(self, record) -> None:
        if not isinstance(record, dict):
            return
        try:
            lit = record["lit"]
            self._hold(Waiting(Arrangement(*lit) if lit else None, str(record["profile"]), guard.load_layout(record["dark"])))
            self._resumed = True
        except (KeyError, TypeError, ValueError) as exc:
            LOG.warning("Could not read what was waiting for the TV: %s", exc)
