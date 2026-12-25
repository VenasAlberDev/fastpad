"""Leitor de um controle: do evdev até uma entrada pronta para a tela. As telas usam vários, por `GamepadGroup`.

Uma thread lê o dispositivo, guarda o estado dos analógicos (`AxisLatch`) e do direcional por eixo e chama
`deliver(entrada)` para cada `PadInput`. Quem usa passa um `deliver` que encaminha para o laço principal
(`GLib.idle_add`): nenhum estado da tela muda nesta thread.

Só há entrega com a captura exclusiva ativa. Sem ela os eventos são lidos e descartados, para a tela que está em
segundo plano não agir junto com o programa em foco.
"""
from __future__ import annotations

import logging
import os
import select
import threading
import time
from typing import NamedTuple

from devices.identity import input_driver
from input.buttons import reference_code
from input.gamepad import AxisLatch, AxisPush, set_exclusive_device_grab
from input.mouse import TRIGGER_PRESS, TRIGGER_RELEASE, pad_layout

LOG = logging.getLogger("fastpad.pad")

EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
SYN_DROPPED = 3
ABS_X, ABS_Y, ABS_RX, ABS_RY = 0, 1, 3, 4
STICK_AXES = {ABS_X: "ABS_X", ABS_Y: "ABS_Y", ABS_RX: "ABS_RX", ABS_RY: "ABS_RY"}
HAT_AXES = range(16, 24)            # ABS_HAT0X a ABS_HAT3Y
POLL_SECONDS = 0.05                 # com o controle em silêncio, relê os analógicos neste intervalo

# Sensação do analógico: parte do curso que vale como direção e a que a encerra. A direção contrária só vale
# depois de um instante, porque a mola passa do centro ao ser solta; segurada, ela é aceita ao fim dele.
STICK_ACTIVATION, STICK_RELEASE = 0.45, 0.22
STICK_OPPOSITE_SECONDS = 0.12
STICK_DELIBERATE = 0.85             # daqui em diante, a direção contrária quase não espera (`AxisLatch`)


class PadInput(NamedTuple):
    """Uma entrada do controle. `type` e `code` são os do evdev.

    Botão: `value` é 1 (apertou), 0 (soltou) ou 2 (repetição). Direcional por eixo: `value` é a direção, -1, 0 ou 1.
    Analógico: `normalized` vai de -1 a 1 e `transition` é a direção recém-aceita, 0 ao voltar ao centro, ou None.
    """
    type: int
    code: int
    value: int
    time: float                     # relógio monotônico, no instante da leitura
    transition: int | None = None
    normalized: float = 0.0
    path: str = ""                  # controle de origem, preenchido por `GamepadGroup`
    from_axis: bool = False         # botão que é um gatilho lido pelo eixo


class GamepadReader:
    def __init__(self, path, deliver, on_error=None, on_late_grab=None, triggers=False):
        """Abre o dispositivo (OSError se não der). `on_error(exc)`, na thread leitora: a leitura parou sozinha;
        `on_late_grab()`, também nela: a captura antes recusada foi conseguida. `triggers`: entrega como botão (LT, RT) o
        gatilho que só existe como eixo, com `from_axis`: os atalhos globais não o leem, e a captura deles o recusa."""
        import evdev
        self.path = path
        self.device = evdev.InputDevice(path)
        self.driver = input_driver(path)        # X e Y chegam na posição do controle de referência
        self.grabbed = False
        self._wanted = False                    # a captura pedida; recusada, a thread leitora insiste
        self._grab_lock = threading.Lock()
        self._deliver = deliver
        self._on_error = on_error
        self._on_late_grab = on_late_grab
        self._latches = {}
        self._pushes = {}           # o que cada empurrão causou, para o log
        self._hats = {}
        self._sent = {}             # última posição entregue de cada analógico
        self._triggers = {}         # eixo do gatilho -> (botão, mínimo, máximo)
        self._pulled = {}           # eixo do gatilho -> apertado?
        self._stop = threading.Event()
        self._wake_read, self._wake_write = os.pipe()
        self._thread = threading.Thread(target=self._run, name="gamepad-reader", daemon=True)
        self._calibrate()
        if triggers:
            self._find_triggers()
        LOG.info("Reading controller %s (%s, driver %s)", self.name, path, self.driver or "?")

    @property
    def name(self):
        return self.device.name

    def _calibrate(self):
        for code, label in STICK_AXES.items():
            try:
                info = self.device.absinfo(code)
                latch = AxisLatch(
                    info.min, info.max, flat=info.flat, initial_value=info.value,
                    activation=STICK_ACTIVATION, release=STICK_RELEASE, candidate_seconds=0.0,
                    rearm_seconds=0.035, opposite_seconds=STICK_OPPOSITE_SECONDS, deliberate=STICK_DELIBERATE,
                )
            except (OSError, ValueError, TypeError) as exc:
                LOG.debug("Axis %s unavailable: %s", label, exc)
                continue
            self._latches[code] = latch
            self._pushes[code] = AxisPush(latch.release)
            self._sent[code] = 0.0
            LOG.debug("Axis %s calibration: raw=%s min=%s max=%s flat=%s %s",
                      label, info.value, info.min, info.max, info.flat, latch.describe())

    def _find_triggers(self):
        """Muitos controles mandam o gatilho dos dois jeitos: nesses, vale o botão."""
        capabilities = self.device.capabilities()
        keys = capabilities.get(EV_KEY, ())
        ranges = {code: info for code, info in capabilities.get(EV_ABS, ())}
        for axis, button in pad_layout(ranges).triggers.items():
            if button not in keys:
                self._triggers[axis] = button, ranges[axis].min, ranges[axis].max
                self._trigger(axis, ranges[axis].value)

    def start(self):
        self._thread.start()

    def has_axis(self, code) -> bool:
        return code in self._latches

    def axis_values(self) -> dict:
        """Posição atual (-1 a 1) de cada analógico."""
        return {code: latch.last_normalized for code, latch in self._latches.items()}

    def set_grabbed(self, enabled) -> bool:
        """Pede ou solta a captura exclusiva e devolve o estado em que ficou.

        Recusada porque outro programa segura o controle, ela é pedida de novo até sair ou deixar de ser querida: ao
        trocar de tela, a que fecha pode soltar o controle depois de a que abre ter pedido."""
        with self._grab_lock:
            self._wanted = bool(enabled)
            return self._change_grab(self._wanted)

    def _change_grab(self, enabled) -> bool:
        if enabled == self.grabbed or self._stop.is_set():
            return self.grabbed
        if set_exclusive_device_grab(self.device, enabled):
            if enabled:
                self._rearm_triggers()
            self.grabbed = enabled
            LOG.info("Exclusive controller grab %s (%s)", "on" if enabled else "released", self.path)
        else:
            # Ao falhar a liberação, o estado anterior fica: a próxima mudança de foco ou o fechamento tenta de novo.
            LOG.warning(
                "Could not %s the exclusive grab of controller %s; "
                "check the permissions or another process that has already grabbed the device",
                "take" if enabled else "release", self.path,
            )
        return self.grabbed

    def stop(self):
        """Encerra a leitura, solta a captura e fecha o dispositivo. Pode ser chamado mais de uma vez."""
        if self._stop.is_set():
            return
        self._stop.set()
        os.write(self._wake_write, b".")
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=0.5)
        if self.grabbed:
            set_exclusive_device_grab(self.device, False)
            self.grabbed = False
        try:
            self.device.close()
        except OSError:
            pass
        if not self._thread.is_alive():
            os.close(self._wake_read)
            os.close(self._wake_write)

    # --- thread leitora -------------------------------------------------------------------------------------
    def _retry_grab(self):
        with self._grab_lock:
            if not self._wanted or self.grabbed or self._stop.is_set() \
                    or not set_exclusive_device_grab(self.device, True):
                return
            self._rearm_triggers()
            self.grabbed = True
        LOG.info("Exclusive controller grab on, after another process released it (%s)", self.path)
        if self._on_late_grab is not None:
            self._on_late_grab()

    def _run(self):
        retry_at = 0.0
        try:
            while not self._stop.is_set():
                ready, _, _ = select.select([self.device.fd, self._wake_read], [], [], POLL_SECONDS)
                if self._stop.is_set():
                    return
                if self._wanted and not self.grabbed and time.monotonic() >= retry_at:
                    self._retry_grab()
                    retry_at = time.monotonic() + POLL_SECONDS
                if not ready:
                    if self.grabbed:
                        self._poll_axes()
                    continue
                for event in self.device.read():
                    if self._stop.is_set():
                        return
                    if event.type == EV_SYN and event.code == SYN_DROPPED:
                        LOG.warning("The kernel reported lost controller events (SYN_DROPPED)")
                    elif self.grabbed:
                        self._translate(event)
        except (OSError, ValueError, AttributeError) as exc:
            if not self._stop.is_set():
                LOG.warning("Controller reading stopped: %s", exc)
                if self._on_error is not None:
                    self._on_error(exc)

    def _poll_axes(self):
        """Um controle pode mandar um único evento ao passar do limite: sem reler, a direção segurada logo depois
        do centro ficaria esperando um evento que não vem."""
        for code in self._latches:
            try:
                self._axis(code, self.device.absinfo(code).value)
            except (OSError, ValueError, TypeError):
                pass
        self._poll_triggers()

    def _poll_triggers(self):
        for code in self._triggers:
            try:
                self._trigger(code, self.device.absinfo(code).value)
            except (OSError, ValueError, TypeError):
                pass

    def _rearm_triggers(self):
        """Sem a captura nada foi lido: o gatilho apertado noutro programa só vale depois de solto."""
        self._pulled = {}
        self._poll_triggers()

    def _translate(self, event):
        if event.type == EV_KEY:
            self._deliver(PadInput(EV_KEY, reference_code(event.code, self.driver), event.value, time.monotonic()))
        elif event.type == EV_ABS and event.code in self._latches:
            self._axis(event.code, event.value)
        elif event.type == EV_ABS and event.code in self._triggers:
            self._trigger(event.code, event.value)
        elif event.type == EV_ABS and event.code in HAT_AXES:
            direction = (event.value > 0) - (event.value < 0)
            if direction != self._hats.get(event.code, 0):
                self._hats[event.code] = direction
                self._deliver(PadInput(EV_ABS, event.code, direction, time.monotonic()))

    def _trigger(self, axis, value):
        button, low, high = self._triggers[axis]
        pull = (value - low) / max(high - low, 1)
        before = self._pulled.get(axis)
        if before is None:
            if pull < TRIGGER_RELEASE:          # apertado ao abrir: só vale depois de solto
                self._pulled[axis] = False
            return
        now = pull > TRIGGER_RELEASE if before else pull >= TRIGGER_PRESS
        if now != before:
            self._pulled[axis] = now
            self._deliver(PadInput(EV_KEY, button, int(now), time.monotonic(), from_axis=True))

    def _axis(self, code, value):
        latch = self._latches[code]
        now = time.monotonic()
        transition = latch.update(value, now)
        if transition is not None:
            LOG.debug("Analog stick: axis=%s raw=%s %s transition=%s", STICK_AXES[code], value, latch.describe(), transition)
        push = self._pushes[code].update(latch.last_normalized, transition, now)
        if push is not None:
            peak, lasted, samples, waited = push
            LOG.debug("Stick push: axis=%s peak=%+.2f lasted=%.0f ms samples=%d %s", STICK_AXES[code], peak, lasted,
                      samples, "ignored" if waited is None else f"accepted after {waited:.0f} ms")
        if transition is not None or latch.last_normalized != self._sent[code]:
            self._sent[code] = latch.last_normalized
            self._deliver(PadInput(EV_ABS, code, value, now, transition, latch.last_normalized))
