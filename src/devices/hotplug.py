"""Detecção de conexão/desconexão de controles por eventos udev (0.10.16).

Sem GTK neste módulo: o agendamento é injetado (``call_soon``/``set_timer``/
``cancel_timer``), de modo que a lógica de debounce é testável sem interface.
No configurador esses ganchos são ``GLib.idle_add``/``GLib.timeout_add``/
``GLib.source_remove``; o callback do observer udev roda em OUTRA thread e só
usa ``call_soon`` para voltar à thread principal.

Política:
- add/change só interessam para nós ``/dev/input/event*`` com ID_INPUT_JOYSTICK=1;
- remove interessa para nós ``event*`` que sejam joystick OU que a última varredura
  tenha visto como controle (propriedades de um nó removido podem vir incompletas);
- vários eventos em sequência (um controle expõe vários nós) viram UMA atualização
  (debounce) e, após connect/change, uma segunda varredura de segurança — a
  permissão de leitura (ACL uaccess) do nó pode chegar milissegundos depois do add.
"""
from __future__ import annotations

import logging

try:
    import pyudev
except Exception:  # pragma: no cover - depende do ambiente
    pyudev = None

LOG = logging.getLogger("fastpad.hotplug")


def classify_udev_event(action, devnode, properties, known_nodes=()):
    """Retorna "connect", "change", "disconnect" ou None (evento irrelevante)."""
    if not devnode or not str(devnode).startswith("/dev/input/event"):
        return None
    properties = properties or {}
    is_joystick = properties.get("ID_INPUT_JOYSTICK") == "1"
    if action == "add":
        return "connect" if is_joystick else None
    if action == "change":
        return "change" if is_joystick else None
    if action == "remove":
        return "disconnect" if (is_joystick or devnode in set(known_nodes or ())) else None
    return None


class HotplugWatcher:
    def __init__(self, on_change, call_soon, set_timer, cancel_timer,
                 debounce_ms=200, retry_ms=1200, known_nodes=None, pyudev_module=None):
        self.on_change = on_change
        self.call_soon = call_soon
        self.set_timer = set_timer
        self.cancel_timer = cancel_timer
        self.debounce_ms = debounce_ms
        self.retry_ms = retry_ms
        self.known_nodes = known_nodes or (lambda: ())
        self._pyudev = pyudev if pyudev_module is None else pyudev_module
        self._observer = None
        self._monitor = None
        self._stopped = False
        self._debounce_timer = None
        self._retry_timer = None
        self._need_retry = False

    # --- ciclo de vida -------------------------------------------------
    def start(self) -> bool:
        """Inicia o observer. False se pyudev/monitor indisponível (use fallback)."""
        if self._pyudev is None:
            LOG.warning("HOTPLUG pyudev unavailable: no event-based detection")
            return False
        try:
            context = self._pyudev.Context()
            self._monitor = self._pyudev.Monitor.from_netlink(context)
            self._monitor.filter_by(subsystem="input")
            self._observer = self._pyudev.MonitorObserver(
                self._monitor, callback=self._on_udev_thread, name="gamepad-config-udev"
            )
            self._observer.start()
        except Exception:
            LOG.exception("HOTPLUG could not start the udev monitor")
            self._observer = None
            self._monitor = None
            return False
        LOG.info("HOTPLUG udev monitor active (add/remove/change events of the input subsystem)")
        return True

    def stop(self):
        self._stopped = True
        for name in ("_debounce_timer", "_retry_timer"):
            handle = getattr(self, name)
            if handle is not None:
                self.cancel_timer(handle)
                setattr(self, name, None)
        observer, self._observer = self._observer, None
        if observer is not None:
            try:
                observer.stop()
            except Exception:
                LOG.debug("HOTPLUG failed to stop the observer", exc_info=True)
        monitor, self._monitor = self._monitor, None
        if monitor is not None:
            try:
                monitor.stop()
            except Exception:
                pass
        LOG.info("HOTPLUG udev monitor stopped")

    # --- thread do observer -------------------------------------------
    def _on_udev_thread(self, device):
        """Roda na thread do pyudev: nada de GTK aqui."""
        try:
            kind = classify_udev_event(
                getattr(device, "action", None), device.device_node,
                dict(device.properties), self.known_nodes(),
            )
            LOG.debug("HOTPLUG udev action=%s node=%s -> %s",
                      getattr(device, "action", None), device.device_node, kind)
            if kind is not None and not self._stopped:
                self.call_soon(self.handle_event, kind)
        except Exception:
            LOG.exception("HOTPLUG error while handling a udev event")

    # --- thread principal ---------------------------------------------
    def handle_event(self, kind):
        if self._stopped:
            return False
        if kind in ("connect", "change"):
            self._need_retry = True
        if self._debounce_timer is not None:
            self.cancel_timer(self._debounce_timer)
        if self._retry_timer is not None:
            # A varredura de segurança pendente é adiada, não perdida: ela volta depois da varredura deste
            # evento (um controle com permissão atrasada não pode ficar "Desconectado").
            self.cancel_timer(self._retry_timer)
            self._retry_timer = None
            self._need_retry = True
        self._debounce_timer = self.set_timer(self.debounce_ms, self._fire)
        return False

    def _fire(self):
        self._debounce_timer = None
        if self._stopped:
            return False
        self.on_change("udev")
        if self._need_retry:
            self._need_retry = False
            self._retry_timer = self.set_timer(self.retry_ms, self._fire_retry)
        return False

    def _fire_retry(self):
        self._retry_timer = None
        if not self._stopped:
            self.on_change("udev-retry")
        return False
