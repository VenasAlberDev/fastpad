"""A TV no serviço: a dona da pergunta "a TV mostra o computador?", e quem a leva até lá.

Quando ela conecta, ou a sessão começa com ela conectada, é ligada e posta na entrada do computador, insistindo até chegar.
Depois disso só é levada de novo se foi desligada e voltou: com outro aplicativo aberto pela pessoa, não se briga. Enquanto o cabo
está ligado, a pergunta se repete, e a resposta fica em `view`, por onde `tv_screens.py` decide se a outra tela pode apagar.

Vale sem nenhuma regra dos monitores. A conversa com a TV é do módulo da marca, escolhido por `modules/tvs.py`. Desligado nas
configurações dele, ou sem TV pareada, os monitores nem são lidos.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from dataclasses import dataclass

import paths
from modules import tvs
from modules.tv_contract import DENIED, OFF, OTHER, SILENT, SHOWS as TV_SHOWS, TIMEOUT
from . import muffin

LOG = logging.getLogger("fastpad.displays")

SETTLE_S = 1.0                               # o cabo que oscila não dispara nada
POLL_S = 5.0
FAST_S, FAST_POLL_S = 20.0, 1.0              # logo depois de uma mudança, a pergunta é mais frequente
MISSES = 2                                   # uma falha só pode ser do Wi-Fi
SILENCE_S = 30.0                             # calada por este tempo, foi desligada, e não a rede que falhou
RETRY_S = 30.0, 60.0, 120.0, 300.0           # entre um preparo que não chegou e o próximo
ASKING, SHOWS, AWAY, MUTE = "asking", "shows", "away", "mute"


@dataclass(frozen=True)
class TvView:
    """O que se sabe da TV vigiada. `ASKING`: ainda não se perguntou; `AWAY`: ela mesma disse que está apagada ou noutro
    aplicativo, e depois disso pode até ter se calado; `MUTE`: não responde, e pode ser só a rede."""
    monitor: str                             # a identidade do monitor
    answer: str


def publish(view: TvView | None) -> None:
    """Para as janelas, que são outros processos. Com o serviço de quem o escreveu já encerrado, `published` não o considera."""
    path = paths.tv_view_path()
    try:
        if view is None:
            path.unlink(missing_ok=True)
            return
        descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump({"pid": os.getpid(), "monitor": view.monitor, "answer": view.answer}, stream)
        os.replace(temporary, path)
    except OSError as exc:
        LOG.warning("Could not tell the windows about the TV: %s", exc)


def published() -> TvView | None:
    """O que o serviço sabe da TV; None se ele não roda ou não a vigia."""
    try:
        raw = json.loads(paths.tv_view_path().read_text(encoding="utf-8"))
        if os.path.exists(f"/proc/{int(raw['pid'])}"):
            return TvView(str(raw["monitor"]), str(raw["answer"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def old_script_active() -> bool:
    """O `hdmi-tv-watch` está rodando? Lido em /proc/locks: tentar a trava poderia impedir o script de começar."""
    try:
        wanted = _lock_identity(paths.old_tv_script_lock())
        with open("/proc/locks", encoding="ascii", errors="replace") as stream:
            locks = [line.split() for line in stream]
    except OSError:
        return False
    return any("FLOCK" in fields and wanted in fields and "->" not in fields for fields in locks)


def _lock_identity(path) -> str:
    """O arquivo como o kernel o escreve em /proc/locks. O dispositivo vem da montagem: no btrfs, o do `stat` é outro."""
    descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    try:
        found = os.fstat(descriptor)
        with open(f"/proc/self/fdinfo/{descriptor}", encoding="ascii") as stream:
            mount = next((line.split()[1] for line in stream if line.startswith("mnt_id:")), "")
    finally:
        os.close(descriptor)
    major, minor = os.major(found.st_dev), os.minor(found.st_dev)
    with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as stream:
        for line in stream:
            fields = line.split()
            if fields[0] == mount:
                major, minor = (int(each) for each in fields[2].split(":"))
    return f"{major:02x}:{minor:02x}:{found.st_ino}"


class TvAutomation:
    """`on_change()` é chamada quando `view` muda, na thread daqui; `awaited()` diz se há telas à espera da TV, que fica com a
    saída dela apagada enquanto isso."""

    def __init__(self, *, settle: float = SETTLE_S, poll: float = POLL_S, on_change=lambda: None):
        self._settle, self._poll = settle, poll
        self.on_change, self.awaited = on_change, lambda: False
        self._module = self._watch = None    # os da TV vigiada
        self._target = None                  # o monitor e a entrada escolhidos
        chosen = tvs.automatic()
        # None: nenhuma TV vigiada, ou não há como saber. Já aqui, para quem reinicia com telas à espera dela não as esquecer.
        self.view: TvView | None = TvView(chosen.settings.monitor, ASKING) if chosen else None
        publish(self.view)
        self._stop_watching = lambda: None
        self._wake, self._stopping = threading.Event(), False
        self._candidate, self._since = None, 0.0
        self._handled = True if paths.tv_automation_path().exists() else None      # None: a sessão começa agora
        self._idle = False                   # rodou desligada: ligar a opção não conta como conectar a TV
        self._blocked = False
        # o preparo
        self._cancel = threading.Event()     # a do que está em andamento
        self._working, self._outcome = False, None
        self._wanted, self._tries, self._retry_at = False, 0, 0.0
        # a vigia
        self._fast_until = self._silent_since = 0.0
        self._forget_answers()

    def start(self) -> None:
        """Na thread do laço do GLib, por onde chegam os avisos do Muffin."""
        self._stop_watching = muffin.watch(self._wake.set)
        threading.Thread(target=self._run, name="tv-automation", daemon=True).start()

    def stop(self) -> None:
        self._stopping = True
        self._stop_watching()
        self._cancel.set()
        self._wake.set()

    def _run(self) -> None:
        while not self._stopping:
            self._wake.clear()               # antes de olhar: o aviso que chega no meio não se perde
            try:
                pause = self.step(time.monotonic())
            except Exception:
                LOG.exception("TV automation failed; it goes on")
                pause = self._poll
            self._wake.wait(pause)
        self._stop_asking()
        publish(None)

    def step(self, now: float) -> float:
        """Uma conferência; devolve quanto esperar até a próxima."""
        chosen = tvs.automatic()
        if chosen is None or self._yields():
            self._give_up()
            self._idle, self._candidate = True, None
            self._forget_answers()
            self._stop_asking()
            self._tell(None)
            return self._poll
        try:
            state = muffin.read()
        except muffin.DisplayError as exc:
            LOG.debug("TV automation could not read the monitors: %s", exc)
            return self._poll
        chosen = tvs.automatic(state.monitors) or chosen         # com TVs de duas marcas, a conectada
        self._follow(chosen.module)
        tv, settings = chosen.tv, chosen.settings
        self._aim((settings.monitor, settings.input))
        monitor = next((each for each in state.monitors if each.identity == settings.monitor), None)
        connected = monitor is not None
        if connected != self._candidate:
            self._candidate, self._since, self._fast_until = connected, now, now + FAST_S
        if connected:
            self._ask(tv, settings, state, monitor, now)
        else:
            self._forget_answers()
            self._stop_asking()
            self._tell(TvView(settings.monitor, ASKING))
        pause = FAST_POLL_S if connected and (now < self._fast_until or self._working or self._misses == 1) else self._poll
        if now - self._since < self._settle:
            return min(pause, self._settle - (now - self._since))
        if self._idle:
            self._idle, self._handled = False, connected
            self._remember(connected)
        elif connected != self._handled:
            self._handled = connected
            self._give_up()
            self._remember(False)
            if connected:
                LOG.info("TV connected; preparing it")
                self._begin(tv, settings.input)
        self._insist(tv, settings.input, now)
        return pause

    def _follow(self, module) -> None:
        """A TV de outra marca é outra TV: o que se sabia da anterior não vale para ela."""
        if module is self._module:
            return
        self._stop_asking()
        if self._module is not None:
            self._start_over()
        self._module, self._watch = module, module.watch()

    def _aim(self, target: tuple) -> None:
        """Outro monitor ou outra entrada nas configurações: o que já foi preparado não vale, e a TV vai à nova."""
        if self._target not in (None, target):
            self._start_over()
        self._target = target

    def _start_over(self) -> None:
        self._give_up()
        self._forget_answers()
        self._candidate, self._handled = None, False

    def _stop_asking(self) -> None:
        if self._watch is not None:
            self._watch.close()

    def _yields(self) -> bool:
        blocked = old_script_active()
        if blocked and not self._blocked:
            LOG.info("TV automation is waiting: hdmi-tv-watch is running")
        self._blocked = blocked
        return blocked

    # --- a pergunta
    def _forget_answers(self) -> None:
        self._last_look = self._last_on = self._layout = None
        self._misses, self._was_off, self._silent = 0, False, False

    def _tell(self, view: TvView | None) -> None:
        if view != self.view:
            self.view = view
            publish(view)
            self.on_change()

    def _ask(self, tv, settings, state, monitor, now: float) -> None:
        look = self._watch.look(tv, settings.input)
        if state.layout != self._layout:     # quem acabou de trocar as telas precisa da resposta de agora
            self._layout, self._fast_until = state.layout, now + FAST_S
        before = self.view.answer if self.view else ASKING
        self._misses = 0 if look.state in (TV_SHOWS, DENIED) else self._misses + 1
        if look.state == DENIED:
            view = None
        elif self._misses == 0:
            view = TvView(settings.monitor, SHOWS)
        elif before == SHOWS and self._misses < MISSES:
            view = self.view
        else:
            said = look.state != SILENT or before == AWAY
            view = TvView(settings.monitor, AWAY if said else MUTE)
        if (look, view) != (self._last_look, self.view):
            LOG.info("TV: %s%s; screens on: %s", look.state, f" ({look.app})" if look.app else "",
                     ", ".join(name for each in state.layout for name in each.connectors))
        if view != self.view:
            self._fast_until = now + FAST_S
        self._last_look = look
        self._tell(view)
        self._notice_return(look, tv, settings.input, monitor.current_mode is not None or self.awaited(), now)

    def _notice_return(self, look, tv, number: int, lit: bool, now: float) -> None:
        """Desligada e ligada de novo com o cabo no lugar, ela volta ao computador. A que só parou de responder no aplicativo que a
        pessoa abriu, não, e sem saber o que ela mostrava é preciso o silêncio longo; nem a que não está em uso como tela."""
        if look.state == SILENT:
            if not self._silent:
                self._silent, self._silent_since = True, now
            self._was_off = self._was_off or self._last_on == TV_SHOWS or now - self._silent_since >= SILENCE_S
            return
        self._silent = False
        if look.state == OFF:
            self._was_off = True
        elif look.state in (TV_SHOWS, OTHER):
            returned, self._was_off, self._last_on = self._was_off, False, look.state
            if returned and look.state == OTHER and lit and self._handled and not self._wanted:
                LOG.info("TV is on again; preparing it")
                self._begin(tv, number)

    # --- o preparo
    def _begin(self, tv, number: int, tries: int = 0) -> None:
        self._cancel = threading.Event()
        self._working, self._outcome, self._wanted, self._tries = True, None, True, tries
        threading.Thread(target=self._work, args=(self._module, tv, number, self._cancel), name="tv-prepare", daemon=True).start()

    def _give_up(self) -> None:
        self._cancel.set()
        self._working = self._wanted = False

    def _insist(self, tv, number: int, now: float) -> None:
        """O preparo que acabou sem chegar recomeça, com pausas cada vez maiores."""
        if self._working and self._outcome is not None:
            self._working = False
            self._wanted = self._outcome == TIMEOUT
            self._retry_at = now + RETRY_S[min(self._tries, len(RETRY_S) - 1)]
        if not self._wanted or self._working:
            return
        if self.view is not None and self.view.answer == SHOWS:
            self._wanted = False             # chegou por outro caminho
            self._remember(True)
        elif now >= self._retry_at:
            self._begin(tv, number, self._tries + 1)

    def _work(self, module, tv, number: int, cancelled: threading.Event) -> None:
        try:
            outcome = module.prepare(tv, number, cancelled=cancelled).outcome
        except Exception:
            LOG.exception("Could not prepare the TV")
            outcome = TIMEOUT
        if cancelled.is_set():               # interrompido pelo reinício do serviço: o próximo refaz
            return
        if outcome != TIMEOUT:
            self._remember(True)
        if cancelled is self._cancel:
            self._outcome = outcome
            self._wake.set()

    @staticmethod
    def _remember(prepared: bool) -> None:
        path = paths.tv_automation_path()
        try:
            path.touch(mode=0o600) if prepared else path.unlink(missing_ok=True)
        except OSError as exc:
            LOG.warning("Could not write the TV automation record: %s", exc)
