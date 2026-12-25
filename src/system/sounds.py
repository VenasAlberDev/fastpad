"""Toca os sons da interface pela `libcanberra` (por ctypes), numa thread própria.

Nada daqui atrasa ou derruba uma tela: `play` só põe o pedido na fila, e sem a biblioteca, sem servidor de áudio ou sem
o arquivo fica um aviso no log e silêncio. As regras (eventos, volume, o que se descarta) estão em `input/sounds.py`."""
from __future__ import annotations

import contextlib
import ctypes
import logging
import queue
import threading
import time

import paths
from input import sounds

LOG = logging.getLogger("fastpad.sounds")

RETRY_SECONDS = 30          # depois de falhar duas vezes seguidas, espera isto para tentar de novo
DRAIN_SECONDS = 0.7         # o som mais longo


class Canberra:
    """Um contexto da libcanberra. OSError se a biblioteca faltar ou recusar um pedido."""
    FINISHED = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p)

    def __init__(self, on_finished):
        """`on_finished(número)`: o som acabou ou foi interrompido; vem de uma thread da biblioteca."""
        self._library = ctypes.CDLL("libcanberra.so.0")
        self._bind()
        self._finished = self.FINISHED(lambda _context, number, _error, _data: on_finished(number))    # não pode ser coletada
        self._context = ctypes.c_void_p()
        self._check(self._library.ca_context_create(ctypes.byref(self._context)))
        self._send(self._library.ca_context_change_props_full, {"application.name": "FastPad",
                                                                "application.id": "fastpad"})

    def _bind(self):
        pointer, text, number = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32
        for name, result, arguments in (
            ("ca_context_create", ctypes.c_int, [ctypes.POINTER(pointer)]),
            ("ca_context_destroy", ctypes.c_int, [pointer]),
            ("ca_context_change_props_full", ctypes.c_int, [pointer, pointer]),
            ("ca_context_play_full", ctypes.c_int, [pointer, number, pointer, self.FINISHED, pointer]),
            ("ca_proplist_create", ctypes.c_int, [ctypes.POINTER(pointer)]),
            ("ca_proplist_destroy", ctypes.c_int, [pointer]),
            ("ca_proplist_sets", ctypes.c_int, [pointer, text, text]),
            ("ca_strerror", text, [ctypes.c_int]),
        ):
            function = getattr(self._library, name)
            function.restype, function.argtypes = result, arguments

    def _check(self, code):
        if code:
            raise OSError((self._library.ca_strerror(code) or b"?").decode(errors="replace"))

    def _send(self, function, properties, before=(), after=()):
        listed = ctypes.c_void_p()
        self._check(self._library.ca_proplist_create(ctypes.byref(listed)))
        try:
            for name, value in properties.items():
                self._check(self._library.ca_proplist_sets(listed, name.encode(), str(value).encode()))
            self._check(function(self._context, *before, listed, *after))
        finally:
            self._library.ca_proplist_destroy(listed)

    def play(self, number, path, volume):
        self._send(self._library.ca_context_play_full, {
            "media.filename": path,
            # Tipo próprio: o sistema guarda um volume por tipo, e "event" é o de todas as notificações.
            "media.role": "fastpad",
            "canberra.volume": volume,
            # Com o cache do servidor de áudio o volume pedido é ignorado, e o som não começa antes.
            "canberra.cache-control": "never",
        }, before=(number,), after=(self._finished, None))

    def close(self):
        """Interrompe o que ainda toca."""
        context, self._context = self._context, ctypes.c_void_p()
        if context:
            self._library.ca_context_destroy(context)


def library_available() -> bool:
    try:
        ctypes.CDLL("libcanberra.so.0")
    except OSError:
        return False
    return True


class SoundPlayer:
    def __init__(self, backend=Canberra, clock=time.monotonic):
        self._backend, self._clock = backend, clock
        self._output = None
        self._silent_until = 0.0
        self._queue = queue.SimpleQueue()
        self._thread = None
        self._changed = threading.Condition()
        self._waiting = 0                   # pedidos na fila ou sendo entregues
        self._playing = set()               # números dos sons que ainda não acabaram
        self._number = 0
        self._last = (None, 0.0)            # último evento pedido e quando
        self.requested = 0                  # quantos sons já foram pedidos, mesmo com eles desligados
        self.enabled, self.volume = False, sounds.DEFAULT_VOLUME

    def configure(self, config):
        """Passa a valer o que está na configuração (já normalizada). Antes disto, nada toca."""
        self.enabled = bool(config.get("sounds_enabled", True))
        self.volume = sounds.normalize_volume(config.get("sounds_volume"))

    def play(self, event):
        """Pede o som de um evento (`sounds.EVENTS`), ou nenhum se `event` for None. Volta na hora."""
        if event is None:
            return
        self.requested += 1
        now, (previous, when) = self._clock(), self._last
        self._last = event, now
        if not self.enabled or sounds.doubled(event, previous, now - when):
            return
        with self._changed:
            self._waiting += 1
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="sounds", daemon=True)
                self._thread.start()
        self._queue.put((event, self.volume, now))

    @contextlib.contextmanager
    def otherwise(self, event):
        """Toca `event` depois do bloco, se o que ele fez não pediu outro som: um botão que abre uma janela só tem o
        som da janela."""
        before = self.requested
        yield
        if self.requested == before:
            self.play(event)

    def drain(self, timeout=DRAIN_SECONDS) -> bool:
        """Espera os sons pedidos acabarem, para o processo não os cortar ao sair. False se o tempo acabou antes."""
        with self._changed:
            return self._changed.wait_for(lambda: not self._waiting and not self._playing, timeout)

    def _run(self):
        while True:
            event, volume, asked = self._queue.get()
            try:
                if not sounds.too_late(event, self._clock() - asked):
                    self._deliver(event, volume)
            except Exception:                   # a thread não pode morrer: os próximos sons dependem dela
                LOG.exception("Unexpected failure playing %s", event)
            finally:
                with self._changed:
                    self._waiting -= 1
                    self._changed.notify_all()

    def _deliver(self, event, volume):
        if self._clock() < self._silent_until:
            return
        path = paths.sounds_dir() / f"{event}.ogg"
        if not path.is_file():
            LOG.warning("Sound file missing: %s", path)
            return
        # A segunda tentativa é com um contexto novo: o servidor de áudio pode ter reiniciado.
        for last in (False, True):
            self._number += 1
            number = self._number
            with self._changed:
                self._playing.add(number)
            try:
                if self._output is None:
                    self._output = self._backend(self._finished)
                self._output.play(number, path, sounds.volume_db(volume))
                return
            except (OSError, AttributeError) as exc:        # AttributeError: biblioteca sem uma das funções
                self._finished(number)
                self._drop_output()
                if last:
                    LOG.warning("Sounds unavailable (%s); trying again in %s s", exc, RETRY_SECONDS)
                    self._silent_until = self._clock() + RETRY_SECONDS

    def _drop_output(self):
        output, self._output = self._output, None
        if output is not None:
            output.close()

    def _finished(self, number):
        with self._changed:
            self._playing.discard(number)
            self._changed.notify_all()


PLAYER = SoundPlayer()
