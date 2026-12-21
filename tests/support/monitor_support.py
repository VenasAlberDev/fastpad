"""Monitor de controles nos testes: aplicativos abertos de mentira e espera pela consulta em segundo plano."""
from __future__ import annotations

import threading
from types import SimpleNamespace

import monitor_main as cl


def open_apps(name=""):
    """Dublê do `OpenAppsTracker`: `name` é o aplicativo em execução ("" = nenhum)."""
    return SimpleNamespace(running=lambda _apps: name)


def settle():
    """Espera a thread que confere os aplicativos e roda o que ela agendou no laço principal."""
    for thread in threading.enumerate():
        if thread.name == "open-apps-check":
            thread.join(5)
            assert not thread.is_alive(), "a consulta dos aplicativos abertos travou"
    while cl.GLib.MainContext.default().iteration(False):
        pass
