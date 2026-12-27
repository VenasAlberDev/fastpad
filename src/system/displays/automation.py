"""Os monitores no serviço: percebe a mudança, espera assentar, devolve as telas de como ficaram da última vez e roda os
scripts das regras.

A memória são os perfis do autorandr (`autorandr.remembered`): vale quando os monitores mudam ou a sessão começa, sem regra
nenhuma; a regra que aplica um perfil passa na frente. Com os mesmos monitores, o que a pessoa mudar fica. Sem perfil para
eles, ou sem o autorandr, quem decide é o Cinnamon. Menos a escala: o autorandr, que também roda sozinho quando a tampa abre,
não a guarda, e o conjunto trocado por outro programa volta à escala que era dele.

Quem avisa é o Muffin; uma conferência periódica cobre o aviso que não vier. O que já foi tratado fica na pasta de
execução do usuário, que dura a sessão: reiniciar o serviço não repete um script, e entrar na sessão com o monitor
ligado conta como conectá-lo. Sem regras e sem o autorandr, nada é lido nem aplicado, a não ser que haja uma TV vigiada:
com só ela acesa, `tv_screens.py` não deixa as duas telas sem mostrar o computador.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from typing import Callable

import paths
from . import autorandr, guard, muffin, scales, scripts
from .automation_rules import Fired, Rule, Seen, monitor_rules, profile_rules
from .rules import EXTEND, Arrangement, DisplayState, LayoutError, build, own_scales, same_layout, shape, with_known_scales
from .tv_screens import TvScreens

LOG = logging.getLogger("fastpad.displays")

SETTLE_S = 2.0                               # sem mudança por este tempo; conexão que oscila não dispara nada
POLL_S = 5.0
LOAD_TRIES, LOAD_PAUSE_S = 3, 1.5            # com as telas ainda mudando, o driver às vezes recusa a troca
RUNNING = "running"


def variables(fired: Fired) -> dict[str, str]:
    """O que o script recebe no ambiente."""
    return {"FASTPAD_EVENT": fired.event, "FASTPAD_MONITOR": fired.rule.monitor_name,
            "FASTPAD_PROFILE": fired.rule.profile or fired.rule.load}


def read_record() -> dict:
    """O registro da sessão; vazio se não há ou não se lê."""
    try:
        record = json.loads(paths.display_automation_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return record if isinstance(record, dict) else {}


def last_results() -> dict[str, dict]:
    """{script: {"time", "outcome", "detail"}} desta sessão."""
    results = read_record().get("results")
    return {name: each for name, each in results.items() if isinstance(each, dict)} if isinstance(results, dict) else {}


class DisplayAutomation:
    """`load_rules()` devolve as regras de agora, e `paused()` diz se outro programa cuida das telas; são chamadas a cada
    conferência. `tv()` diz o que se sabe da TV (`TvAutomation.view`); quando isso mudar, chame `wake`."""

    def __init__(self, load_rules: Callable[[], tuple[Rule, ...]], *, settle: float = SETTLE_S, poll: float = POLL_S,
                 limit: float = scripts.LIMIT_S, load_pause: float = LOAD_PAUSE_S,
                 paused: Callable[[], bool] = lambda: False, tv=lambda: None):
        self._load_rules, self._settle, self._poll, self._limit = load_rules, settle, poll, limit
        self._load_pause, self._ended, self._paused = load_pause, threading.Event(), paused
        self._stop_watching = lambda: None
        self._wake, self._stopping = threading.Event(), False
        self._candidate = self._handled = None
        self._since = 0.0
        self._moved = False                  # um monitor saiu ou entrou desde a última vez, mesmo que já tenha voltado
        self._tried = False                  # houve uma troca em prova: a escala que ficou é escolha da pessoa
        self._shape = None                   # o último conjunto tratado, sem a escala
        self._scales: dict = {}              # e as escalas dele
        self._idle = False                   # rodou sem ter o que fazer: passar a ter não conta como conectar
        record = read_record()
        self._known = self._read_known(record)
        self._tv = tv
        self._screens = TvScreens(tv, self._enter, self._ended.wait, record.get("tv"))
        self._lock = threading.Lock()        # guarda os campos abaixo e o arquivo
        self._results: dict[str, dict] = last_results()
        self._running: dict[str, dict] = {}
        self._pending: dict[str, dict] = {}

    # --- vida
    def start(self) -> None:
        """Na thread do laço do GLib, por onde chegam os avisos do Muffin."""
        self._stop_watching = muffin.watch(self._wake.set)
        threading.Thread(target=self._run, name="display-automation", daemon=True).start()

    def wake(self) -> None:
        """Confere já. De qualquer thread."""
        self._wake.set()

    def awaits_tv(self) -> bool:
        """Há telas à espera de que a TV mostre o computador? De qualquer thread."""
        return self._screens.waiting is not None

    def stop(self) -> None:
        self._stopping = True
        self._ended.set()
        self._stop_watching()
        self._wake.set()

    def _run(self) -> None:
        while not self._stopping:
            self._wake.clear()               # antes de olhar: o aviso que chega no meio não se perde
            try:
                pause = self.step(time.monotonic())
            except Exception:
                LOG.exception("Display automation failed; it goes on")
                pause = self._poll
            self._wake.wait(pause)

    # --- uma conferência
    def step(self, now: float) -> float:
        """Devolve quanto esperar até a próxima."""
        rules = self._load_rules()
        paused = self._paused()
        nothing = paused or not (rules or autorandr.available())
        if nothing and not self._idle:
            self._idle, self._known, self._candidate, self._handled, self._moved = True, None, None, None, False
            self._write()
        if paused or nothing and self._tv() is None:
            self._forget_waiting()
            return self._poll
        try:
            state = muffin.read()
        except muffin.DisplayError as exc:
            LOG.debug("Display automation could not read the monitors: %s", exc)
            return self._poll
        if guard.trial_running():            # as telas podem voltar: só conta o que ficar
            self._candidate, self._tried = None, True
            self._screens.tried()
            return self._settle
        waiting = self._screens.waiting
        changed = self._screens.follow(state, now)
        if self._screens.waiting != waiting:
            self._write()
        if changed:
            return self._settle
        if nothing:
            return self._poll
        monitors = frozenset(each.identity for each in state.monitors)
        seen = (monitors, state.layout)
        if seen != self._candidate:
            self._moved = self._moved or self._candidate is not None and self._candidate[0] != monitors
            self._candidate, self._since = seen, now
        if now - self._since < self._settle:
            return self._settle - (now - self._since)
        if self._screens.waiting and not self._moved and self._known is not None and self._known.monitors == monitors:
            self._handled, self._tried = seen, False         # telas provisórias: não são de ninguém, nem disparam nada
            return self._poll
        if seen != self._handled or self._moved:
            self._handled, moved, self._moved = seen, self._moved, False
            self._handle(rules, monitors, state, moved, now)
        self._tried = False
        return self._poll

    def _handle(self, rules, monitors, state: DisplayState, moved: bool, now: float) -> None:
        before_shape, self._shape = self._shape, shape(state.layout)
        before_scales, self._scales = self._scales, own_scales(state)
        found = self._profiles()
        active = self._active(rules, found)
        if self._known is None:
            self._known = Seen(monitors, active) if self._idle else Seen()
            if self._idle:
                self._idle = False
                self._write()
                return
        before = self._known
        moved = moved or monitors != before.monitors
        fired = monitor_rules(rules, before, monitors)
        last = autorandr.remembered(found) if moved else None
        wanted = next((each.rule.load for each in fired if each.rule.load), "") or (last.name if last else "")
        switches = bool(wanted) and not any(each.name == wanted and each.current for each in found)
        waits = bool(wanted) and self._screens.must_wait(state, wanted)
        if waits:
            self._screens.wait(state, wanted, now)
        elif wanted:
            self._screens.forget()
        if switches or waits:
            active = ""                      # o que vale é o que vai entrar, visto na próxima conferência
        else:
            fired += profile_rules(rules, before, monitors, active)
        kept = before.profile if monitors == before.monitors else ""
        self._known = Seen(monitors, active or kept)
        self._write()                        # antes de agir: cair no meio não repete os scripts
        if wanted and not waits:
            mark = guard.hold()              # as escalas do caminho não são de ninguém: nenhuma janela as guarda
            try:
                known = scales.memory()      # antes da troca: depois dela, a escala vista pode ser a que se perdeu
                entered = not switches or self._load(wanted)
                if not entered:
                    guard.restore(state)     # as tentativas podem ter deixado todas ligadas
                self._put_scales(known.of)
            finally:
                if mark is not None:
                    mark.close()
            if not entered:
                active = self._active(rules, self._profiles())       # vale o que ficou nas telas
                fired += profile_rules(rules, before, monitors, active)
                self._known = Seen(monitors, active or kept)
                self._write()
        elif not moved and not self._screens.waiting:
            lost = scales.lost(state) if not self._tried and before_shape not in (None, self._shape) else {}
            if lost:
                LOG.info("The screens were changed by another program, with another scale")
                self._put_scales(lambda _state: lost, marked=True)
            else:
                scales.remember(state, before=before_scales if before_shape == self._shape else None)
        started = set()
        for each in fired:
            LOG.info("Display rule fired: %s %s", each.event, each.rule.monitor_name or each.rule.profile)
            if each.rule.script and each.rule.script not in started:
                started.add(each.rule.script)
                self._start_script(each.rule.script, variables(each))

    def _forget_waiting(self) -> None:
        if self._screens.waiting:
            self._screens.forget()
            self._write()

    def _enter(self, name: str) -> bool:
        """O perfil que esperava a TV, se já não está nas telas, e as escalas."""
        known = scales.memory()
        entered = any(each.name == name and each.current for each in self._profiles()) or self._load(name)
        if entered:
            self._put_scales(known.of)
        return entered

    @staticmethod
    def _profiles() -> tuple[autorandr.Profile, ...]:
        if not autorandr.available():
            return ()
        try:
            return autorandr.profiles()
        except autorandr.AutorandrError as exc:
            LOG.warning("Autorandr could not list the profiles: %s", exc)
            return ()

    @staticmethod
    def _active(rules, found) -> str:
        """O perfil nas telas, feito para estes monitores. Entre iguais, o que alguma regra espera."""
        current = [each.name for each in found if each.current and each.detected]
        awaited = {rule.profile for rule in rules}
        return next((name for name in current if name in awaited), current[0] if current else "")

    def _load(self, name: str) -> bool:
        """Tenta de novo se falhar. Cada vez confere os monitores: se mudaram no meio, o perfil já não serve."""
        if not autorandr.available():
            LOG.warning("The rule wants the profile %s, but autorandr is not installed", name)
            return False
        for attempt in range(1, LOAD_TRIES + 1):
            try:
                if any(each.name == name and each.detected for each in autorandr.profiles()):
                    autorandr.load(name)
                    LOG.info("Autorandr profile applied: %s", name)
                    return True
                LOG.warning("The profile %s is not for the connected monitors; not applied", name)
                return False
            except autorandr.AutorandrError as exc:
                LOG.warning("Autorandr could not apply the profile %s (attempt %s of %s): %s", name, attempt, LOAD_TRIES, exc)
            if attempt < LOAD_TRIES:
                self._light_all()
                if self._ended.wait(self._load_pause):
                    break
        return False

    @staticmethod
    def _light_all() -> None:
        """Liga todas as telas: o xrandr recusa apagar uma e acender outra no mesmo pedido."""
        try:
            state = muffin.read()
            if len(state.monitors) > 1 and any(monitor.current_mode is None for monitor in state.monitors):
                muffin.apply(build(state, Arrangement(EXTEND)), state.serial)
        except (muffin.DisplayError, LayoutError) as exc:
            LOG.warning("Could not turn on every monitor: %s", exc)

    def _put_scales(self, known: Callable[[DisplayState], dict], marked: bool = False) -> None:
        """O autorandr não guarda a escala. `known`: as que valem com as telas como estiverem. `marked`: marca a troca, para nenhuma janela guardar a do caminho."""
        mark = guard.hold() if marked else None
        try:
            state = muffin.read()
            wanted = with_known_scales(state, known(state))
            if not same_layout(wanted, state.layout):
                muffin.apply(wanted, state.serial)
                muffin.settle(wanted, self._ended.wait)
                LOG.info("Scale of the monitors put back: %s", wanted)
        except (muffin.DisplayError, LayoutError) as exc:
            LOG.warning("The scale of the monitors was not put back: %s", exc)
        finally:
            if mark is not None:
                mark.close()

    # --- scripts: um de cada por vez; o evento que chega no meio roda depois, se for outro
    def _start_script(self, name: str, wanted: dict) -> None:
        with self._lock:
            if name in self._running:
                self._pending.pop(name, None)
                if wanted != self._running[name]:
                    self._pending[name] = wanted
                LOG.info("Script %s is still running", name)
                return
            self._running[name] = wanted
        threading.Thread(target=self._run_script, args=(name, wanted), name="display-script", daemon=True).start()

    def _run_script(self, name: str, wanted: dict | None) -> None:
        while wanted is not None:
            self._report(name, RUNNING)
            try:
                result = scripts.run(name, wanted, self._limit, wait_turn=self._limit)
            except OSError as exc:
                result = scripts.Result(scripts.REFUSED, exc.strerror or str(exc))
            if result.outcome == scripts.DONE:
                LOG.info("Script %s ended well", name)
            else:
                LOG.warning("Script %s: %s %s", name, result.outcome, result.detail)
            self._report(name, result.outcome, result.detail)
            with self._lock:
                wanted = self._pending.pop(name, None)
                if wanted is None:
                    del self._running[name]
                else:
                    self._running[name] = wanted

    def _report(self, name: str, outcome: str, detail: str = "") -> None:
        with self._lock:
            self._results[name] = {"time": time.time(), "outcome": outcome, "detail": detail}
        self._write()

    # --- o registro da sessão
    @staticmethod
    def _read_known(record) -> Seen | None:
        monitors, profile = record.get("monitors"), record.get("profile")
        if not isinstance(monitors, list) or not all(isinstance(each, str) for each in monitors):
            return None
        return Seen(frozenset(monitors), profile if isinstance(profile, str) else "")

    def _write(self) -> None:
        with self._lock:
            known = self._known
            record = {"results": self._results, "tv": self._screens.record()}
            if known is not None:
                record.update(monitors=sorted(known.monitors), profile=known.profile)
            path = paths.display_automation_path()
            try:
                descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
                with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                    json.dump(record, stream)
                os.replace(temporary, path)
            except OSError as exc:
                LOG.warning("Could not write the display automation record: %s", exc)
