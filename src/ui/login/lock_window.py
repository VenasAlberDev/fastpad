"""A tela de bloqueio: a nossa aparência dentro da janela do bloqueio do Cinnamon, que continua dono da tela e da senha.

Um processo da sessão espera o Cinnamon bloquear (`ActiveChanged`), põe uma janela dentro da dele e a tira ao desbloquear.
Qualquer falha tira a nossa e deixa a original, que sempre esteve lá, embaixo.
"""
from __future__ import annotations

import getpass
import logging
import os
import signal
import time
from pathlib import Path

from system.instance import hold_lock_screen_shown, release_prompt_lock
from system.lock_stage import LockStage
from system.login_files import read_picture
from ..common import timers
from ..gtk import Gdk, Gio, GLib, Gtk
from .lock_conversation import LockConversation
from .machine import STATUS_SECONDS, machine_state, system_identity
from .original_lock import NotThere, OriginalLock, Slow
from .pad import ScreenPad
from .screen import LoginScreen, Person
from .session import Session
from .takeover import WakePad
from .worker import Worker

LOG = logging.getLogger("fastpad.lock")
SAVER, SAVER_PATH = "org.cinnamon.ScreenSaver", "/org/cinnamon/ScreenSaver"
AWAKE_EVERY, ASLEEP_EVERY = 100, 250            # ms entre as leituras do original
LOOK_EVERY = 10                                 # ms: a janela do bloqueio no servidor X
FIND_EVERY = 50                                 # ms: o bloqueio pode demorar a entrar na acessibilidade
PATIENCE = 5.0                                  # segundos sem resposta do original antes de a nossa sair. Sair com ele ocupado
                                                # é pior: ele não se desenha, e o que estava embaixo dos dois aparece
BEAT, LONGEST_BEAT = 100, 0.3                   # ms e segundos: o passo de `_beat`, e o que conta dele depois de uma parada
HUNG_SECONDS = 20                               # parada por esse tempo, a nossa tela sai da frente. Ao suspender, o servidor X para
                                                # por uns 6 s com o computador ainda acordado
SEARCH_SECONDS = 5.0                            # depois de mudar algo nos monitores, a original pode refazer a janela dela
SIGNAL_AFTER = 1000                             # ms: a janela refeita e o aviso dela, que vem depois
RETURN_AFTER, RETURNS = 1000, 3                 # ms e vezes por bloqueio: volta, se o original só demorou a responder
MOST_WAITING = 2                                # pedidos na fila: além disso, apagar mantido continuaria depois de soltar
ACTIVITY_SECONDS = 1.0                          # o original dorme com 30 s sem uso


def person():
    """Quem está nesta sessão, com a foto de onde o original também a lê."""
    name = GLib.get_real_name()
    faces = (Path.home() / ".face", Path("/var/lib/AccountsService/icons") / getpass.getuser())
    return Person(name if name and name != "Unknown" else getpass.getuser(),
                  next((str(face) for face in faces if face.is_file()), ""))


class _ScreenFromAfar:
    """A `LoginScreen` para quem está na linha de trabalho: o que ela pede é feito na da tela."""

    def __init__(self, screen, worker):
        self.update = lambda **changes: worker.tell(lambda: screen.update(**changes))


class LockWatcher:
    """Espera o bloqueio e põe a nossa tela nele. `connect`: como falar com o original, a partir do pid dele. `wallpaper()`: o arquivo da
    imagem de fundo escolhida, ou "". `on_locked()`: a sessão bloqueou, e a tela ainda não apareceu. `on_button()`: a original fica à vista até apertarem um botão do controle, como no login."""

    def __init__(self, connect=OriginalLock, make_pad=ScreenPad, wake_display=None, wallpaper=lambda: "", on_button=lambda: False,
                 make_waiting=WakePad, on_locked=lambda: None):
        self.connect, self.make_pad, self.wake_display = connect, make_pad, wake_display or (lambda: None)
        self.wallpaper, self.on_button, self.make_waiting, self.on_locked = wallpaper, on_button, make_waiting, on_locked
        self.waiting = None                         # o controle que espera o botão, com a original à vista
        self.stage = LockStage()
        self.plug = self.screen = self.pad = self.talk = self.timer = self.provider = self.status_timer = None
        self.worker = None
        self.hurry = False                          # mudou algo durante a leitura: ler de novo em seguida
        self.shown = None                           # a trava que diz ao modo mouse que o controle é desta tela
        self.background = None                      # (para qual tela e arquivo, a foto já no tamanho): o próximo bloqueio não espera
        self.look = None                            # o mesmo da tela em uso
        self.used = float("-inf")
        self.returns = 0
        self.silence = 0.0                          # segundos sem resposta do original, só os em que ele poderia responder
        self.beat = self.search = None              # temporizadores: o que conta o silêncio, e o que procura a janela refeita
        self.window = None                          # a do original em que a nossa está
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.session = Session(self._session_changed)
        self._prepare()
        self.listening = self.bus.signal_subscribe(None, SAVER, "ActiveChanged", SAVER_PATH, None, Gio.DBusSignalFlags.NONE, self._signalled)
        screen = Gdk.Screen.get_default()
        self.watching = [(screen, screen.connect(name, lambda _screen: self._search())) for name in ("monitors-changed", "size-changed")]
        if self._ask("GetActive"):                  # começou com a sessão já bloqueada
            self._locked()

    def _prepare(self):
        """Lê a foto antes do primeiro bloqueio: é a maior parte da espera."""
        screen, self.look = self._screen(lambda *_action: None)
        screen.read_background()
        self.background = self.look, screen.background
        screen.destroy()

    def _screen(self, on_action):
        """A tela no tamanho do monitor e a chave do fundo dela; só lê a imagem se a guardada não servir."""
        area, density = self._area()
        path = self.wallpaper()
        try:
            changed = os.stat(path).st_mtime_ns if path else 0
        except OSError:
            changed = None
        look = area.width, area.height, density, path, changed
        ready = self.background is not None and self.background[0] == look
        screen = LoginScreen(area.width, area.height, on_action, density, photo=None if ready else read_picture(path))
        if ready:
            screen.background = self.background[1]
        return screen, look

    def close(self):
        """Tira a nossa tela e deixa de esperar os próximos bloqueios."""
        self.bus.signal_unsubscribe(self.listening)
        for screen, handler in self.watching:
            screen.disconnect(handler)
        self._stop_waiting()
        self.uncover()

    @staticmethod
    def _area():
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        return monitor.get_geometry(), monitor.get_scale_factor()

    # --- o bloqueio do Cinnamon ---------------------------------------------------------------------------------
    def _signalled(self, _bus, _sender, _path, _interface, _signal, values):
        self.returns = 0
        active = values.unpack()[0]
        found = self.stage.find() if active and self.plug is not None else None
        if found is not None and found[0] == self.window:   # a nossa já está na janela refeita: falta conversar com ela
            self._hang_up()
            self._find_original()
            return
        covered = self.plug is not None
        self.uncover()                              # outro monitor: o original refez a janela, e a nossa foi com a antiga
        if not active:
            self._stop_waiting()
        elif covered:
            self.cover()
        elif self.waiting is None:
            self._locked()

    def _locked(self):
        self.on_locked()
        self._wait() if self.on_button() else self.cover()

    def _wait(self):
        """A original à vista. A trava já vale: no modo mouse, o serviço ficaria com o controle, e o botão não chegaria aqui."""
        self.shown = hold_lock_screen_shown()
        self.waiting = self.make_waiting(lambda: GLib.idle_add(self._called))   # não se fecha o controle no meio do aviso dele
        self.waiting.start()
        self.waiting.set_grabbed(self.session.active)
        LOG.info("Waiting for a controller button")

    def _called(self):
        if self.waiting is not None:
            LOG.info("Controller button: opening the FastPad lock screen")
            self._stop_waiting(keep_shown=True)
            self._pad_used()
            self.cover()
        return False

    def _stop_waiting(self, keep_shown=False):
        """`keep_shown`: a nossa tela vem em seguida, e o modo mouse não toma o controle no meio."""
        if self.waiting is None:
            return
        self.waiting.stop()
        self.waiting = None
        if not keep_shown:
            release_prompt_lock(self.shown)
            self.shown = None

    def _back(self):
        """"Tela do sistema": a original de volta, à espera de outro botão."""
        if self.plug is not None:
            LOG.info("Going back to the original lock screen")
            self.uncover()
            self._wait()
        return False

    def _search(self):
        """O original refaz a janela por cima da nossa e só avisa depois: procura a nova, para ele não aparecer enquanto isso."""
        if self.plug is None:
            return
        timers.cancel(self.search)
        until = time.monotonic() + SEARCH_SECONDS

        def look():
            if self._move():
                return False
            if time.monotonic() < until:
                return True
            self.search = None
            return False
        self.search = GLib.timeout_add(LOOK_EVERY, look)

    def _move(self):
        """True: o original refez a janela, e a nossa tela foi para a nova."""
        found = self.stage.find()
        if found is None or found[0] == self.window:
            return False
        LOG.info("The original made its window again")
        self.uncover()
        self.started = time.monotonic()
        self._put(found) and self._again(SIGNAL_AFTER, self._find_original)
        return True

    def _beat(self):
        """Uma parada nossa (o computador suspendeu, o servidor X parou) vale um passo só, e em segundo plano não conta: ao suspender,
        há driver que troca de terminal, e sem o servidor X o original não responde."""
        now = time.monotonic()
        if self.session.active:
            self.silence += min(now - self.last_beat, LONGEST_BEAT)
        self.last_beat = now
        return True

    def _ask(self, method, name=SAVER, path=SAVER_PATH, interface=SAVER, arguments=None):
        """A resposta, ou None; não inicia o original, se ele não estiver aberto."""
        try:
            return self.bus.call_sync(name, path, interface, method, arguments, None, Gio.DBusCallFlags.NO_AUTO_START, 2000,
                                      None).unpack()[0]
        except GLib.Error as exc:
            LOG.info("No answer to %s: %s", method, exc.message)
            return None

    def cover(self):
        """O aviso do D-Bus pode chegar antes de a janela aparecer no servidor X: procura até achar."""
        self.started = time.monotonic()
        self._cover() and self._again(LOOK_EVERY, self._cover)

    def _cover(self):
        """True: ainda não há janela, procurar de novo."""
        found = self.stage.find()
        if found is None:
            if time.monotonic() - self.started < PATIENCE:
                return True
            LOG.error("The lock window was not found; the original stays")
            self.uncover()
            return False
        self._put(found) and self._find_original()
        return False

    def _put(self, found):
        """A nossa tela na janela do original; False se não deu."""
        window, width, height = found
        signal.alarm(HUNG_SECONDS)                  # se este processo travar, o kernel o encerra, e a original aparece
        # O bloqueio pode sair no meio de um desenho nosso: o erro do servidor X não pode derrubar este processo.
        Gdk.error_trap_push()
        try:
            self._build(window, width, height)
        except Exception:
            LOG.exception("The lock screen could not be built; the original stays")
            self.uncover()
            return False
        self.shown = self.shown or hold_lock_screen_shown()
        LOG.info("Lock covered in %.0f ms", (time.monotonic() - self.started) * 1000)
        self.window, self.silence, self.last_beat = window, 0.0, time.monotonic()
        self.beat = GLib.timeout_add(BEAT, self._beat)
        return True

    def _build(self, window, width, height):
        display = Gdk.Display.get_default()
        area, density = self._area()
        self.screen, self.look = self._screen(self._act)
        screen = self.screen
        self.provider = screen.scale.provider()
        Gtk.StyleContext.add_provider_for_screen(display.get_default_screen(), self.provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        screen.update(people=(person(),), power=False, busy=True, original=self.on_button(), **system_identity(), **machine_state())
        plug = self.plug = Gtk.Plug.new(window)
        plug.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
        for event in ("motion-notify-event", "button-press-event"):
            plug.connect(event, lambda *_event: self.activity() and False)
        plug.connect("delete-event", lambda *_event: True)
        place = Gtk.Fixed()                         # a janela cobre todos os monitores; a tela fica no principal
        place.put(screen, area.x, area.y)
        plug.add(place)
        plug.set_default_size(width // density, height // density)
        plug.show_all()
        plug.get_window().set_cursor(Gdk.Cursor.new_from_name(display, "default"))
        display.sync()
        self.stage.show(plug.get_window().get_xid())    # quem a mostraria é o dono da janela de fora, que não sabe dela

    def _find_original(self):
        """Repete-se até o original aparecer na acessibilidade; sem ele, a nossa tela sai. Ele demora a responder: a conversa
        toda com ele fica fora da linha que desenha."""
        signal.alarm(HUNG_SECONDS)
        pid = self._ask("GetConnectionUnixProcessID", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                        GLib.Variant("(s)", (SAVER,)))
        if self.worker is None:
            self.worker = Worker()
        self.worker.do(lambda: self.connect(pid), self._found)
        return False

    def _found(self, original, error):
        if error is not None:
            if isinstance(error, NotThere) and self.silence < PATIENCE:
                self._again(FIND_EVERY, self._find_original)
                return
            LOG.error("No conversation with the original lock (%s); it stays in sight", error)
            self.uncover()
            if isinstance(error, Slow):
                self._again(RETURN_AFTER, self._return)
            return
        talk = self.talk = LockConversation(original)
        screen = _ScreenFromAfar(self.screen, self.worker)
        worker = self.worker

        def start():
            original.listen(lambda count: worker.stopped or self._typed(count))
            talk.start(screen, busy=False)
        worker.do(start, self._started)

    def _started(self, _result, error):
        if self._answered(error):
            self.pad = self.make_pad(self.screen, on_connected=self._pad_connected, on_used=self._pad_used)
            self.pad.start()
            self.pad.set_grabbed(self.session.active)
            self._again(AWAKE_EVERY, self._refresh)
            self.status_timer = GLib.timeout_add_seconds(STATUS_SECONDS, self._refresh_status)
            LOG.info("Lock screen ready")

    def _hang_up(self):
        """Fim da conversa com o original; a nossa tela fica."""
        self.timer, self.status_timer = timers.cancel(self.timer), timers.cancel(self.status_timer)
        if self.worker is not None:
            self.worker.stop()
        if self.talk is not None:
            self.talk.original.forget()
        if self.pad is not None:
            self.pad.stop()
        self.pad = self.talk = self.worker = None
        self.hurry, self.silence = False, 0.0

    def uncover(self):
        self._hang_up()
        self.beat, self.search = timers.cancel(self.beat), timers.cancel(self.search)
        release_prompt_lock(self.shown)
        if self.screen is not None:
            if self.screen.background:
                self.background = self.look, self.screen.background
            self.screen.destroy()
        if self.provider is not None:
            Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), self.provider)
        if self.plug is not None:
            self.plug.destroy()
        if self.screen is not None:
            Gdk.Display.get_default().sync()
            Gdk.error_trap_pop_ignored()
        self.plug = self.screen = self.provider = self.shown = self.window = None
        signal.alarm(0)

    # --- enquanto bloqueado ---------------------------------------------------------------------------------------
    def _again(self, delay, function):
        """`function` a cada `delay` ms, enquanto devolver True."""
        def run():
            self.timer = None
            if function() and self.timer is None:
                self._again(delay, function)
            return False
        self.timer = GLib.timeout_add(delay, run)

    def _answered(self, error):
        """True: a conversa continua."""
        if error is None:
            self.silence = 0.0
            return True
        if isinstance(error, Slow):
            if self.silence < PATIENCE:
                return True
            LOG.error("The original lock did not answer for %.0f s", PATIENCE)
        elif isinstance(error, NotThere) and self._move():      # a janela antiga saiu antes de a procura achar a nova
            return False
        elif isinstance(error, NotThere):           # também ao desbloquear: ele some antes de avisar
            LOG.info("The original lock is not answering (%s)", error)
        else:
            LOG.error("The lock screen failed; the original stays in sight", exc_info=error)
        self.uncover()                              # o temporizador do `_again` é um só: este toma o lugar do da leitura
        self._again(RETURN_AFTER, self._return)
        return False

    def _return(self):
        if self.returns < RETURNS and self._ask("GetActive"):
            self.returns += 1
            LOG.warning("Still locked: covering it again")
            self.cover()
        return False

    def _act(self, name, value):
        if name == "original":
            GLib.idle_add(self._back)               # não se desfaz a tela no meio do clique nela
            return
        if self.talk is None or name == "erase" and self.worker.pending >= MOST_WAITING:
            return
        self.activity()
        talk = self.talk
        self.worker.do(lambda: talk.act(name, value), lambda _result, error: self._answered(error))

    def _refresh(self):
        signal.alarm(HUNG_SECONDS)
        self.worker.do(self.talk.refresh, self._refreshed)
        return False

    def _typed(self, count):
        """O original avisou que o texto mudou: a bolinha aparece já, e a leitura confirma."""
        if self.worker.pending:
            self.hurry = True
            return
        if self.screen.state.revealed is None and not self.screen.state.busy:
            self.screen.update(typed=count)
        if self.pad is not None:
            self.timer = timers.cancel(self.timer)
            self._refresh()

    def _refreshed(self, _result, error):
        if self._answered(error):
            if self.hurry:
                self.hurry = False
                self._refresh()
                return
            reading = self.talk.reading
            self._again(AWAKE_EVERY if reading is not None and reading.awake else ASLEEP_EVERY, self._refresh)

    def _refresh_status(self):
        self.screen.update(**machine_state())
        return True

    def activity(self):
        """O original não vê o controle nem o mouse sobre a nossa janela: sem isto, dormiria no meio da senha."""
        now = time.monotonic()
        asleep = self.talk is None or self.talk.reading is None or not self.talk.reading.awake
        if now - self.used < (0.1 if asleep else ACTIVITY_SECONDS):
            return
        self.used = now
        self.bus.call(SAVER, SAVER_PATH, SAVER, "SimulateUserActivity", None, None, Gio.DBusCallFlags.NO_AUTO_START, 2000,
                      None, None)

    def _pad_used(self):
        self.wake_display()                         # só pelo controle: o mouse já acende o monitor, e o passo do ponteiro voltaria aqui
        self.activity()

    def _pad_connected(self, family):
        if self.screen is not None and not self.screen.state.typed and not self.screen.state.family:
            self.screen.update(family=family)

    def _session_changed(self, active):
        """Com outra sessão à frente, o controle é dela: a tela de login também o quer."""
        LOG.info("Session %s", "in front" if active else "in the background")
        for pad in (self.pad, self.waiting):
            if pad is not None:
                pad.set_grabbed(active)
        if active:
            self._search()
