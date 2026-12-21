"""Leitor de teclas direto do evdev, para o atalho global (monitor) e para o seu remapeador.

O X11 só enxerga códigos de tecla até 255 (evdev 247): teclas como a NitroSense (KEY_PRESENTATION = 425)
chegam ao GTK como nada. Nada aqui faz EVIOCGRAB: o sistema continua recebendo as teclas.

`read_keys` é o laço de um dispositivo. `KeyCapture` o usa em todos os dispositivos de teclas legíveis pelo
usuário e avisa cada tecla pressionada com o conjunto de teclas que já estava segurado.

Não depende de GTK: os callbacks rodam na thread leitora; quem usa deve encaminhar para o laço principal.
"""
from __future__ import annotations

import logging
import os
import select
import threading

from devices.identity import udev_properties

LOG = logging.getLogger("fastpad.keycapture")

EV_KEY = 1
BTN_MOUSE, BTN_SOUTH, BTN_TOUCH = 0x110, 0x130, 0x14A
KEY_A, KEY_Z, KEY_ENTER = 30, 44, 28


def accepts_device(key_codes, properties=None) -> bool:
    """O dispositivo serve para o atalho global? Regra única do monitor e do Remapear.

    Serve um teclado (pelo udev ou por ter A, Z e Enter), mesmo com mouse no mesmo nó, e um conjunto de botões
    soltos, como os de atalho do notebook. Mouse, touchpad e controle não servem, ainda que tenham teclas de mídia.
    """
    keys = set(key_codes or ())
    if not keys:
        return False
    if (properties or {}).get("ID_INPUT_KEYBOARD") == "1" or {KEY_A, KEY_Z, KEY_ENTER} <= keys:
        return True
    return not keys & {BTN_MOUSE, BTN_SOUTH, BTN_TOUCH}


def may_have_keys(properties) -> bool:
    """Pelas propriedades udev, vale a pena abrir o nó? Tampa, sensor, mouse e touchpad não têm teclas.

    Sem as propriedades (udev indisponível) a resposta é sim: quem abre confere as teclas de fato.
    """
    if not (properties or {}).get("ID_INPUT"):
        return True
    return "1" in (properties.get("ID_INPUT_KEY"), properties.get("ID_INPUT_KEYBOARD"))


def _properties(path) -> dict:
    """Propriedades udev do nó; vazio se o udev não responder."""
    try:
        return udev_properties(path)
    except Exception:
        return {}


def list_key_devices() -> list[str]:
    """Nós legíveis que podem ter teclas."""
    import evdev
    return [path for path in evdev.list_devices() if may_have_keys(_properties(path))]


def read_keys(device, stop, on_key, timeout=0.25):
    """Chama `on_key(code, value)` a cada evento de tecla até `stop` ser sinalizado (laço da thread leitora).

    `value`: 1 = apertou, 0 = soltou, 2 = repetição. Os erros de leitura (`OSError`, `ValueError`) sobem.
    """
    while not stop.is_set():
        ready, _, _ = select.select([device.fd], [], [], timeout)
        if not ready:
            continue
        for event in device.read():
            if stop.is_set():
                return
            if event.type == EV_KEY:
                on_key(event.code, event.value)


class PressedKeys:
    """Teclas seguradas em todos os dispositivos juntos: Ctrl no teclado e Nitro noutro nó são uma combinação."""

    def __init__(self):
        self._lock = threading.Lock()
        self._by_device = {}

    def press(self, path, code) -> set:
        """Registra a tecla e devolve tudo o que está segurado."""
        with self._lock:
            self._by_device.setdefault(path, set()).add(code)
            return set().union(*self._by_device.values())

    def release(self, path, code):
        with self._lock:
            self._by_device.get(path, set()).discard(code)

    def forget(self, path):
        """O dispositivo saiu: o que estava segurado nele não será solto."""
        with self._lock:
            self._by_device.pop(path, None)


class KeyCapture:
    """Lê eventos de tecla de todos os dispositivos de teclas acessíveis, em threads."""

    def __init__(self, on_press, list_devices=None, open_device=None, on_release=None):
        self.on_press = on_press
        self.on_release = on_release      # 0.12.0: opcional; chamado ao soltar uma tecla (thread leitora)
        self._list_devices = list_devices
        self._open_device = open_device
        self._stop = threading.Event()
        self._threads = []
        self._lock = threading.Lock()
        self._held = set()
        self.devices_opened = 0

    def _default_devices(self):
        import evdev
        self._list_devices = list_key_devices
        self._open_device = evdev.InputDevice

    def start(self) -> int:
        """Abre os dispositivos e inicia a leitura. Retorna quantos estão sendo lidos (0 = só o GTK)."""
        if self._list_devices is None or self._open_device is None:
            if os.environ.get("FASTPAD_NO_EVDEV_CAPTURE"):
                return 0            # testes automatizados: nunca ler os /dev/input reais do usuário
            try:
                self._default_devices()
            except ImportError:
                LOG.warning("KEYCAPTURE evdev unavailable: only keys visible to GTK will be captured")
                return 0
        try:
            paths = list(self._list_devices())
        except Exception as exc:
            LOG.warning("KEYCAPTURE could not list devices: %s", exc)
            return 0
        for path in paths:
            try:
                device = self._open_device(path)
            except (OSError, PermissionError):
                continue            # sem permissão (ex.: teclado interno): fica só com o GTK
            try:
                keys = device.capabilities().get(EV_KEY, [])
            except Exception:
                keys = []
            if not accepts_device(keys, _properties(path)):
                try:
                    device.close()
                except OSError:
                    pass
                continue
            thread = threading.Thread(target=self._read, args=(device,), name="key-capture", daemon=True)
            self._threads.append(thread)
            thread.start()
            self.devices_opened += 1
            LOG.debug("KEYCAPTURE reading %s (%s)", path, getattr(device, "name", "?"))
        return self.devices_opened

    def _read(self, device):
        try:
            read_keys(device, self._stop, self._on_key, timeout=0.1)
        except (OSError, ValueError):
            pass
        finally:
            try:
                device.close()
            except OSError:
                pass

    def _on_key(self, code, value):
        if value == 1:
            with self._lock:
                held = frozenset(self._held)
                self._held.add(code)
            try:
                self.on_press(code, held)
            except Exception:
                LOG.exception("KEYCAPTURE callback failed")
        elif value == 0:
            with self._lock:
                self._held.discard(code)
            if self.on_release is not None:
                try:
                    self.on_release(code)
                except Exception:
                    LOG.exception("KEYCAPTURE release callback failed")

    def stop(self):
        self._stop.set()
        for thread in self._threads:
            thread.join(0.5)
