"""O que o Launcher faz com um aplicativo configurado: iniciar, trazer para a frente e fechar.

Sem GTK: a janela chama estas funções e mostra o resultado.
"""
from __future__ import annotations

import logging
import os
import subprocess
import time

from launcher.rules import build_launch_argv
from system import processes, x11_windows

LOG = logging.getLogger("fastpad")

CLOSE_TIMEOUT_SECONDS = 5.0
STARTING_SECONDS = 20.0         # tempo que um aplicativo recém-iniciado pode levar para mostrar a janela
_launched_at = {}               # (comando, argumentos) -> quando foi iniciado por aqui
_launched = {}                  # (comando, argumentos) -> o aplicativo, enquanto o monitor o acompanha


def _popen(argv):
    return subprocess.Popen(
        argv, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _argv(app):
    return build_launch_argv(app.get("command", ""), app.get("arguments", ""))


def launch(app):
    """Inicia o aplicativo. OSError ou ValueError se não der."""
    name = app.get("name", str(app.get("command", "")).strip())
    argv = _argv(app)
    LOG.info("Starting %s: %r", name, argv)
    child = _popen(argv)
    key = app.get("command"), app.get("arguments")
    _launched_at[key], _launched[key] = time.monotonic(), dict(app)
    LOG.info("Process started: pid=%s application=%s", child.pid, name)


def with_launched(apps, is_open):
    """`apps` e os que este processo iniciou e não estão entre eles (vieram de "Todos os aplicativos").

    `is_open(app)`: ele ainda roda, na última fotografia. Os que saíram são esquecidos.
    """
    apps = list(apps)
    keys = {(app.get("command"), app.get("arguments")) for app in apps if isinstance(app, dict)}
    for key, app in list(_launched.items()):
        if key in keys:
            continue
        if time.monotonic() - _launched_at.get(key, 0.0) < STARTING_SECONDS or is_open(app):
            apps.append(app)
        else:
            _launched.pop(key, None)
    return apps


def open_or_bring_to_front(app):
    """O que o atalho próprio do aplicativo faz. OSError ou ValueError se não der para iniciar.

    True se abriu ou veio para a frente; False se não conseguiu; None se ainda está abrindo, sem janela."""
    if not processes.is_application_running(app):
        launch(app)
        return True
    return bring_to_front(app)


def _is_starting(app):
    """Iniciado por aqui há pouco: pode ainda não ter mostrado a janela."""
    launched = _launched_at.get((app.get("command"), app.get("arguments")))
    return launched is not None and time.monotonic() - launched < STARTING_SECONDS


def running_indices(apps):
    """Posições dos aplicativos que estão em execução."""
    running = set()
    for index, app in enumerate(apps):
        try:
            if processes.is_application_running(app):
                running.add(index)
        except Exception:
            LOG.debug("Failed to check the process of application %s", app.get("name"), exc_info=True)
    return running


def bring_to_front(app, wanted=lambda: True):
    """Ativa a janela do aplicativo já aberto, em vez de iniciar outro; False se não conseguiu, None se ainda está abrindo.

    Procura também pela classe e pelo PID: a Steam em Big Picture tem o título "Steam", não
    "Steam (Big Picture)". Sem janela encontrada, relança o comando: um aplicativo de instância única
    repassa a ativação ao processo que já existe. Um que ainda está abrindo não é relançado: seria outra cópia.
    `wanted()`: se ainda o querem, conferido antes de cada passo que muda a tela; False se deixaram de querer.
    """
    name = str(app.get("name", "")).strip()
    try:
        pids = processes.application_process_pids(app)
    except Exception:
        pids = []
    for window_id in x11_windows.find_app_window_ids(app, pids, os.getpid())[:3]:
        if not wanted():
            return False
        if x11_windows.activate_window_id(window_id):
            LOG.info("Existing window activated: %s (id=%s)", name, window_id)
            x11_windows.activate_window_id_later(window_id)
            return True
    if not wanted():
        return False
    if x11_windows.activate_window_by_title(name):
        LOG.info("Existing window activated: %s", name)
        return True
    if not wanted():
        return False
    if _is_starting(app):
        LOG.info("%s is still opening; nothing to activate", name)
        return None
    try:
        _popen(_argv(app))
    except (OSError, ValueError) as exc:
        LOG.warning("Could not activate %s: %s", name, exc)
        return False
    LOG.info("Asked the existing instance to activate: %s", name)
    return True


def close(app, kill_children=True):
    """Fecha o aplicativo e espera ele sair. Devolve (pedido aceito, ainda em execução)."""
    requested = processes.close_application_processes(app, kill_children=kill_children)
    deadline = time.monotonic() + CLOSE_TIMEOUT_SECONDS
    still_running = True
    while time.monotonic() < deadline:
        try:
            still_running = processes.is_application_running(app)
        except Exception:
            still_running = True
        if not still_running:
            break
        time.sleep(0.12)
    return requested, still_running
