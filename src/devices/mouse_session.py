"""O modo mouse de um controle: ligar, capturar, emitir no ritmo do relógio e desligar sem deixar nada preso.

Roda na thread que já lê os botões daquele controle (`launcher/monitor.py`), sobre o mesmo dispositivo: a captura
exclusiva tira o controle dos outros programas, e o monitor segue vendo os atalhos. Só `stop` pode ser chamado de outra
thread.

Ao ligar, a captura espera todos os botões serem soltos e os analógicos voltarem ao centro; ao desligar, a soltura do
controle espera o mesmo dos botões. Assim o programa em foco vê toda soltura do que viu ser apertado.

Uma tela do FastPad que abre com o modo ligado só o suspende: ele volta quando ela fecha (`wanted`).

`wanted` e os pedidos de outra thread mudam sob `_lock`: um pedido de desligar que chega enquanto o modo liga vale.
"""
from __future__ import annotations

import logging
import math
import threading
import time

from input.buttons import reference_code
from input.gamepad import set_exclusive_device_grab
from input.mouse import ALT_KEY, SWITCH_KEYS, MouseEngine, MouseSettings

LOG = logging.getLogger("fastpad.mouse")

EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
SYN_DROPPED = 3
# Ritmo do ponteiro, com ou sem eventos do controle. Tem de ser bem menor que um quadro da tela: com 8 ms, numa de
# 144 Hz (6,9 ms), 14% dos quadros não tinham movimento e o ponteiro parecia agarrar.
STEP_SECONDS = 0.002
IDLE_SECONDS = 0.25                 # desligado: a espera que o monitor sempre usou
WAIT_SECONDS = 0.02                 # esperando os botões serem soltos, ou ligado com os analógicos no centro
REST_LIMIT_SECONDS = 1.0            # um analógico com folga, que nunca volta ao centro, não impede de ligar
RELEASE_LIMIT_SECONDS = 2.0
# Trocar de janela: o Alt fica apertado por este tempo depois de soltar o botão, para o próximo aperto seguir na lista.
# Solto antes de a lista do Cinnamon aparecer (0,1 s), ele iria sempre à janela seguinte, mesmo pedindo a anterior.
SWITCH_SECONDS = 0.6
BLOCKED_CHECK_SECONDS = 0.1         # uma tela do FastPad que abre em outro processo precisa do controle logo

OFF, ARMING, ON, LEAVING = "off", "arming", "on", "leaving"


class MouseSession:
    def __init__(self, device, driver, *, make_emitter, run_action, notify, is_blocked, load_settings=MouseSettings,
                 on_wanted=lambda wanted: None, home_codes=(316,), make_window_reader=None):
        """`notify(evento, detalhe)`: "on", "off", "lost" (controle desconectado), "blocked" (tela do
        FastPad aberta), "busy" (outro programa capturou o controle) ou "failed" (com o motivo). `run_action(ação)`, das
        funções do sistema e dos comandos, não pode demorar. `load_settings()` é lida cada vez que o modo liga.
        `on_wanted(bool)`: o usuário passou a querer o modo, ou deixou de querer.
        `is_blocked()`: há uma tela do FastPad aberta, e ela é a dona do controle.
        `make_window_reader()`: quem lê a janela em foco (`system/x11_focus.py`); sem ele, as regras por
        programa não agem."""
        self.device = device
        self.driver = driver
        self.home_codes = home_codes
        self.state = OFF
        self._make_emitter = make_emitter
        self._run_action = run_action
        self._load_settings = load_settings
        self._on_wanted = on_wanted
        self.wanted = False
        self._notify = notify
        self._is_blocked = is_blocked
        self._emitter = None
        self._engine = None
        self._make_window_reader = make_window_reader
        self._windows = None            # aberto no primeiro botão que precisar dele
        self._grabbed = False
        self._switch_ends = None        # trocando de janela, com o Alt apertado: quando soltá-lo
        self._lock = threading.RLock()
        self._unwanted = False          # pediram para desligar desde que ele começou a ligar
        self._stop_asked = threading.Event()
        self._start_asked = threading.Event()
        self._is_off = threading.Event()
        self._is_off.set()
        self._since = self._last_step = self._last_check = 0.0

    @property
    def active(self) -> bool:
        return self.state != OFF

    def wait_seconds(self, now) -> float:
        if self.state == ON and self._engine.moving:
            return min(STEP_SECONDS, max(0.0, self._last_step + STEP_SECONDS - now))
        return IDLE_SECONDS if self.state == OFF else WAIT_SECONDS

    def toggle(self, now):
        """A combinação foi apertada."""
        if self.state == ON:
            self._want(False)
            self._release_output()
            self._enter(LEAVING, now)
            self._notify("off", "")
        elif self.state == ARMING:
            self._want(False)
            self.close()
        elif self._is_blocked():
            self._notify("blocked", "")
        else:
            self._start(now)

    def request_start(self):
        """De outra thread: liga assim que não houver uma tela do FastPad aberta."""
        with self._lock:
            self._start_asked.set()

    def stop(self, timeout=0.3, suspend=False) -> bool:
        """De outra thread: desliga e espera o controle ser solto. `suspend`: volta quando a tela que vai abrir fechar."""
        with self._lock:
            if not suspend:
                self._start_asked.clear()
                self._unwanted = True
                self._want(False)
            self._stop_asked.set()
        return self._is_off.wait(timeout)

    def close(self, event=""):
        """Desliga já: solta o que estiver apertado e devolve o controle. Na thread do controle."""
        was_on = self.state in (ARMING, ON)
        self._release_output()
        if self._grabbed:
            set_exclusive_device_grab(self.device, False)
            self._grabbed = False
        if self.state != OFF:
            LOG.info("Mouse mode released the controller (%s)", event or "off")
        self.state = OFF
        self._is_off.set()
        if event:
            self._want(False)
        if event and was_on:
            self._notify(event, "")

    def feed(self, event):
        """Um evento do controle, na ordem em que chegou."""
        if self.state != ON:
            return
        try:
            if event.type == EV_KEY:
                if event.value != 2:
                    self._emit(self._engine.key(reference_code(event.code, self.driver), event.value == 1))
            elif event.type == EV_ABS:
                self._emit(self._engine.axis(event.code, event.value))
            elif event.type == EV_SYN and event.code == SYN_DROPPED:
                LOG.warning("Controller events were lost; releasing everything and reading the state again")
                self._emit(self._engine.release_all())
                self._engine = self._new_engine()
                self._read_state()
                self._ignore_held_buttons()
        except RuntimeError as exc:
            self._fail(exc)

    def tick(self, now):
        """A cada volta do laço, com ou sem eventos."""
        if self._switch_ends is not None and now >= self._switch_ends:
            try:
                self._end_switch()
            except RuntimeError as exc:
                self._fail(exc)
                return
        if self.state == OFF:
            if (self.wanted or self._start_asked.is_set()) and not self._is_blocked():
                with self._lock:        # de novo: o pedido de desligar pode ter chegado durante a conferência
                    if self.wanted or self._start_asked.is_set():
                        self._start_asked.clear()
                        self._start(now)
            return
        if self.state == ON:
            try:
                self._emit(self._engine.tick(now))
            except RuntimeError as exc:
                self._fail(exc)
                return
        if self._stop_asked.is_set():
            self.close()
        elif self.state == LEAVING:
            if not self.device.active_keys() or now - self._since > RELEASE_LIMIT_SECONDS:
                self.close()
        elif self.state == ARMING:
            self._arm(now)
        elif now - self._last_check >= BLOCKED_CHECK_SECONDS and self._blocked(now):
            self.close()                # suspenso: `wanted` o religa quando a tela fechar
        elif not self._engine.moving:
            self._step(now)             # para a rolagem e zera a contagem do tempo parado
        elif now - self._last_step >= STEP_SECONDS:
            self._step(now)

    # --- por dentro
    def _start(self, now):
        with self._lock:
            self._stop_asked.clear()
            self._unwanted = False
            self._is_off.clear()
            self._enter(ARMING, now)

    def _want(self, wanted):
        with self._lock:
            if wanted != self.wanted:
                self.wanted = wanted
                self._on_wanted(wanted)

    def _enter(self, state, now):
        self.state, self._since = state, now

    def _blocked(self, now):
        self._last_check = now
        return self._is_blocked()

    def _arm(self, now):
        if self.device.active_keys():
            self._since = now
            return
        if self._engine is None:
            self._engine = self._new_engine()
        self._read_state()
        if not self._engine.at_rest and now - self._since < REST_LIMIT_SECONDS:
            return
        if self._blocked(now):
            self.close("" if self.wanted else "blocked")
            return
        try:
            self._emitter = self._make_emitter()
        except (RuntimeError, OSError, AttributeError) as exc:
            self._fail(exc)
            return
        self._grabbed = self._grabbed or set_exclusive_device_grab(self.device, True)
        if not self._grabbed:
            self.close("busy")
            return
        self._read_state()
        self._ignore_held_buttons()
        self._last_step = now
        with self._lock:
            unwanted = self._unwanted
            if not unwanted:
                self._enter(ON, now)
                self._want(True)
        if unwanted:
            self.close()
            return
        LOG.info("Mouse mode on: %s (%s), axes %s", self.device.name, self.device.path, self._engine.layout)
        self._notify("on", "")

    def _new_engine(self):
        ranges = {code: (info.min, info.max) for code, info in self.device.capabilities().get(EV_ABS, ())}
        return MouseEngine(ranges, self.home_codes, self._load_settings(), self._focused_window)

    def _focused_window(self):
        """(programa, título) em foco, ou None: sem a leitura, o botão faz a função normal."""
        if self._make_window_reader is None:
            return None
        try:
            if self._windows is None:
                self._windows = self._make_window_reader()
            return self._windows.focused()
        except (RuntimeError, OSError, AttributeError) as exc:
            LOG.warning("Could not read the focused window (%s); using the normal button function", exc)
            self._close_windows()
            return None

    def _close_windows(self):
        windows, self._windows = self._windows, None
        if windows is not None:
            windows.close()

    def _read_state(self):
        """Posição atual dos eixos. Só para analógicos e gatilhos: um gatilho apertado agora não age até ser solto."""
        layout = self._engine.layout
        for code in (*layout.pointer, *layout.wheel, *layout.triggers):
            self._engine.axis(code, self.device.absinfo(code).value)

    def _ignore_held_buttons(self):
        self._engine.ignore_until_released(
            reference_code(code, self.driver) for code in self.device.active_keys())

    def _step(self, now):
        dx, dy, wheel = self._engine.step(now - self._last_step)
        self._last_step = now
        try:
            self._emitter.move(dx, dy)
            self._emitter.scroll(*wheel)
        except RuntimeError as exc:
            self._fail(exc)

    def _emit(self, actions):
        for action, pressed in actions:
            if action.kind == "system" and action.value in SWITCH_KEYS:
                self._switch_window(SWITCH_KEYS[action.value], pressed)
                continue
            if pressed:
                self._end_switch()          # com o Alt apertado, um clique ou uma tecla faria outra coisa
            if action.kind == "button":
                self._emitter.button(action.value, pressed)
            elif pressed and action.kind == "keys":
                self._emitter.tap_keys(action.value)
            elif pressed:
                self._run_action(action)

    def _switch_window(self, keys, pressed):
        """Como Alt+Tab com a mão: a lista fica aberta enquanto o botão estiver apertado e um pouco depois."""
        if pressed:
            self._emitter.key(ALT_KEY, True)
            self._switch_ends = math.inf
            self._emitter.tap_keys(keys)
        elif self._switch_ends is not None:
            self._switch_ends = time.monotonic() + SWITCH_SECONDS

    def _end_switch(self):
        if self._switch_ends is not None:
            self._switch_ends = None
            self._emitter.key(ALT_KEY, False)

    def _release_output(self):
        self._engine = self._switch_ends = None         # fechar o emissor solta o Alt
        self._close_windows()
        emitter, self._emitter = self._emitter, None
        if emitter is not None:
            emitter.close()

    def _fail(self, exc):
        LOG.error("Mouse mode stopped: %s", exc)
        self._want(False)
        self.close()
        self._notify("failed", str(exc))
