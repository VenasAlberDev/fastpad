"""O que as configurações e o Launcher leem e pedem das telas, sem GTK: o estado, a troca em prova, os perfis e a automação.

Tudo o que espera o sistema roda em threads; as respostas chegam por `call_soon`, na thread da janela.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from .. import mouse_mode
from . import autorandr, experimental, guard, muffin, scales, scripts
from .guard import APPLIED, KEPT
from .tv_automation import old_script_active
from .rules import ONLY, Arrangement, DisplayState, Layout, LayoutError, build, carried, original, same_layout
from .trial import Trial
from .tv_screens import lid_closed

LOG = logging.getLogger("fastpad.displays")
SWITCH_S = 5.0                # o Muffin refaz as telas logo depois de a opção mudar
SWITCH_PAUSE_S = 0.2
LID_CLOSED = "the lid is closed"
TRIAL_RUNNING = "a screen change is waiting for confirmation"


class DisplayService:
    """`call_soon(função)` a roda na thread da janela."""

    def __init__(self, call_soon: Callable[[Callable[[], None]], object]):
        self._call_soon = call_soon
        self._listener: Callable[[DisplayState | None], None] | None = None
        self._stop_watching = lambda: None
        self._closed = False
        self._trying = False                 # uma troca em prova: o que está nas telas pode não ficar
        self._chosen = False                 # uma troca daqui foi mantida, e ainda não se leu o que ficou
        self._learner = scales.Learner()
        self._lock = threading.Lock()
        self._reading = self._read_again = False

    def start(self, listener: Callable[[DisplayState | None], None]) -> None:
        """`listener(estado)`: agora e a cada mudança das telas; None sem o Muffin."""
        self._listener = listener
        self._stop_watching = muffin.watch(self.refresh)
        self.refresh()

    def close(self) -> None:
        self._closed = True
        self._stop_watching()

    def _tell(self, function, *args) -> None:
        def run():
            if not self._closed:
                function(*args)
            return False                     # um idle do GLib roda uma vez só
        self._call_soon(run)

    # --- leitura
    def refresh(self) -> None:
        """Relê. Um pedido durante uma leitura a repete ao fim: a última leitura é sempre posterior ao último aviso."""
        with self._lock:
            if self._reading:
                self._read_again = True
                return
            self._reading = True
        threading.Thread(target=self._read, name="fastpad-displays-read", daemon=True).start()

    def _read(self) -> None:
        while True:
            try:
                before = guard.temporary()                   # de outra janela do FastPad, ou do serviço à espera da TV
                found = muffin.read()
                learn = not (self._trying or before or guard.temporary())
                state = self._learner.take(found, learn, chosen=self._chosen)
                if learn:
                    self._chosen = False
            except muffin.DisplayError as exc:
                LOG.info("Could not read the monitors: %s", exc)
                state = None
            with self._lock:
                if not self._read_again:
                    self._reading = False
                    break
                self._read_again = False
        self._tell(self._listener, state)

    # --- troca
    @staticmethod
    def latest(state: DisplayState) -> DisplayState:
        """O de agora, para uma troca escolhida há mais tempo; `state` se não se lê. A TV que liga renova o serial, e o conjunto
        escolhido continua a valer se as telas são as mesmas."""
        try:
            now = muffin.read()
        except muffin.DisplayError as exc:
            LOG.info("Could not read the monitors: %s", exc)
            return state
        return now if {each.identity for each in now.monitors} == {each.identity for each in state.monitors} else state

    @staticmethod
    def safe_layout(state: DisplayState) -> Layout:
        """Só a tela embutida, que a pessoa vê com certeza; vazio se não há, ou se a tampa está fechada."""
        builtin = next((each.connector for each in state.monitors if each.builtin), None)
        return build(state, Arrangement(ONLY, builtin)) if builtin and not lid_closed() else ()

    def try_layout(self, state: DisplayState, layout: Layout, seconds: float,
                   on_event: Callable[[str, str], None], **safety) -> Trial:
        """Troca as telas; sem `keep()` em `seconds`, volta sozinha. OSError se a troca nem começou. `safety`: o que `Trial` aceita."""
        def told(event, detail):
            if event != APPLIED:
                self._chosen = event == KEPT
                if not self._chosen:
                    self._learner.undone()
                self._trying = False         # por último: uma leitura em andamento já pode guardar
                self.refresh()               # o que ficou nas telas é o que se guarda
            self._tell(on_event, event, detail)
        self._trying = True
        try:
            return Trial(state, layout, seconds, told, **safety)
        except OSError:
            self._trying = False
            raise

    def remember(self, on_done: Callable[[str], None]) -> None:
        """Usar sempre o que está nas telas, sem o autorandr: o Cinnamon grava, depois de uma pergunta dele mesmo.
        `on_done("")`, ou o motivo de não ter dado."""
        def work():
            state = muffin.read()                # de agora: a troca que acabou de ser mantida mudou o serial
            muffin.apply(state.layout, state.serial, muffin.PERSISTENT)
        self._run(work, muffin.DisplayError, lambda _result, error: on_done(error))

    # --- perfis do autorandr
    @staticmethod
    def has_profiles() -> bool:
        return autorandr.available()

    def read_profiles(self, on_done: Callable[[tuple, str], None]) -> None:
        """`on_done(perfis, erro)`; o erro é "" se deu certo."""
        self._run(autorandr.profiles, autorandr.AutorandrError, lambda found, error: on_done(found or (), error))

    def keep_in_profile(self, wanted: str, on_done: Callable[[tuple[str, bool] | None, str], None]) -> None:
        """`on_done((perfil, se foi gravado), erro)`. Termina mesmo se a janela fechar antes. Com o `hdmi-tv-watch` rodando nada
        é gravado, e o perfil é None: um perfil nosso passaria à frente do `tvpai`, que é quem liga a TV para ele."""
        def work():
            if old_script_active():
                LOG.info("Displays: profile not saved, hdmi-tv-watch is running")
                return None
            return autorandr.keep(wanted)
        self._run(work, autorandr.AutorandrError, on_done, finish=True)

    # --- redefinir
    def reset(self, on_done: Callable[[str], None]) -> None:
        """`on_done("")`, ou o motivo de não ter dado; entre eles `rules.NO_BUILT_IN` e `LID_CLOSED`, em que ninguém veria a única tela acesa,
        e `TRIAL_RUNNING`: a troca em prova noutra janela, ao terminar, desfaria isto.

        Fica só a tela embutida, como veio, e o que o FastPad lembrava das telas é esquecido. Os perfis da pessoa e o pareamento da TV ficam."""
        def work():
            if lid_closed():
                raise LayoutError(LID_CLOSED)
            mark = guard.hold()                  # as telas do caminho não são de ninguém
            if mark is None and guard.trial_running():
                raise LayoutError(TRIAL_RUNNING)
            try:
                state = muffin.read()
                wanted = original(state)         # antes de esquecer: sem tela embutida, nada muda
                if not same_layout(wanted, state.layout):
                    muffin.apply(wanted, state.serial)
                    muffin.settle(wanted)
                guard.cancel_waiting()           # o que esperava a TV também é esquecido
                self._forget_all()
            finally:
                if mark is not None:
                    mark.close()
            LOG.info("Screens reset: %s", wanted)
            self.refresh()
        self._run(work, (muffin.DisplayError, LayoutError), lambda _result, error: on_done(error), finish=True)

    @staticmethod
    def _forget_all() -> None:
        """O conjunto de agora é guardado no lugar: sem ele, valeria um perfil antigo na próxima vez que estes monitores voltassem."""
        scales.forget()
        if not autorandr.available():
            return
        try:
            autorandr.forget_own()
            if not old_script_active():
                autorandr.save(autorandr.own_name("original", autorandr.profiles()))
        except autorandr.AutorandrError as exc:
            LOG.warning("Displays: %s", exc)

    # --- uma escala em cada tela
    def read_own_scale(self, on_done: Callable[[bool | None], None]) -> None:
        """`on_done(ligada)`; None: este sistema não tem a opção."""
        self._run(experimental.own_scale_enabled, (), lambda enabled, _error: on_done(enabled))

    def set_own_scale(self, enabled: bool, on_done: Callable[[str], None]) -> None:
        """`on_done("")`, ou o motivo de não ter dado. As telas ficam como estão: ao trocar a opção, o Muffin refaz o
        conjunto que ele tem guardado, e um que só vale agora se perderia."""
        def work():
            try:
                before = muffin.read()
            except muffin.DisplayError as exc:
                LOG.warning("Displays: %s", exc)
                before = None
            experimental.set_own_scale(enabled)
            if before is not None and before.same_scale == enabled:
                self._put_back(before)
        self._run(work, experimental.SettingsError, lambda _result, error: on_done(error), finish=True)

    @staticmethod
    def _put_back(before: DisplayState) -> None:
        try:
            ends = time.monotonic() + SWITCH_S
            now = muffin.read()
            while now.same_scale == before.same_scale:
                if time.monotonic() > ends:
                    LOG.warning("Muffin did not follow the option; leaving the screens as they are")
                    return
                time.sleep(SWITCH_PAUSE_S)
                now = muffin.read()
            wanted = carried(before, now)
            if not same_layout(wanted, now.layout):
                muffin.apply(wanted, now.serial)
                muffin.settle(wanted)
                LOG.info("DISPLAYS put back after the option: %s", wanted)
        except (muffin.DisplayError, LayoutError) as exc:
            LOG.warning("The screens were not put back after the option: %s", exc)

    # --- automação
    @staticmethod
    def automation_running() -> bool:
        """O serviço do FastPad, que cumpre as regras, está rodando?"""
        return mouse_mode.active_device() is not None

    @staticmethod
    def script_problem(script: str) -> str:
        """`scripts.MISSING`, `scripts.REFUSED` ou ""."""
        return scripts.problem(script)

    def _run(self, work, expected, on_done, finish=False) -> None:
        """`work()` numa thread; `on_done(resultado, erro)` na da janela. `finish`: o programa espera por ela ao sair."""
        def run():
            try:
                result, error = work(), ""
            except expected as exc:
                LOG.warning("Displays: %s", exc)
                result, error = None, str(exc)
            self._tell(on_done, result, error)
        threading.Thread(target=run, name="fastpad-displays-work", daemon=not finish).start()
