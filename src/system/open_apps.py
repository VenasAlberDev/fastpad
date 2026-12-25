"""Sabe se há um aplicativo do Launcher, ou um programa iniciado por ele, em execução.

Depois que um programa termina, o kernel não diz mais quem ele tinha aberto (o ppid dos filhos muda). Por isso
o monitor fotografa a família de cada aplicativo enquanto ele vive: um jogo aberto pelo Heroic continua
contando depois que o Heroic é fechado. Processos são guardados com o instante de início, para um PID
reaproveitado não valer como o antigo.

Limites: não vê o que abriu e perdeu o pai entre duas fotografias, nem o que já estava órfão quando o monitor
iniciou.
"""
from __future__ import annotations

import logging
import threading

LOG = logging.getLogger("fastpad")

SAMPLE_SECONDS = 10.0


def _app_key(app):
    return str(app.get("command", "")), str(app.get("arguments", ""))


class OpenAppsTracker:
    """`find_pids(app)`, `family(pids, table)` e `read_table()` ({pid: (ppid, sid, início)}) leem os processos."""

    def __init__(self, find_pids, family, read_table):
        self._find_pids, self._family, self._read_table = find_pids, family, read_table
        self._lock = threading.Lock()
        self._members = {}                  # aplicativo -> {pid: início}
        self._last_processes = None
        self._settled = False

    def running(self, apps):
        """Nome do primeiro aplicativo em execução (ele ou o que abriu), ou "". Pode demorar (`flatpak ps`)."""
        with self._lock:
            return self._update(apps)

    def is_open(self, app):
        """Se havia algum processo dele na última fotografia."""
        return bool(self._members.get(_app_key(app)))

    def sample(self, apps):
        """Fotografia periódica. Sem processo novo não há o que aprender, então só lê a tabela (barato).

        Um processo pode ser visto entre o fork e o exec, ainda com o nome do pai; por isso a fotografia
        seguinte a uma mudança também é completa.
        """
        with self._lock:
            processes = {(pid, entry[2]) for pid, entry in self._read_table().items()}
            changed = self._last_processes is None or bool(processes - self._last_processes)
            self._last_processes = processes
            if changed or not self._settled:
                self._update(apps)
            self._settled = not changed

    def _update(self, apps):
        apps = [app for app in apps or [] if isinstance(app, dict)]
        keys = {_app_key(app) for app in apps}
        self._members = {key: value for key, value in self._members.items() if key in keys}
        found = {_app_key(app): self._find_pids(app) for app in apps}
        table = self._read_table()          # depois da busca: todo PID achado e ainda vivo está nela
        first = ""
        for app in apps:
            key = _app_key(app)
            alive = {pid for pid, start in self._members.get(key, {}).items()
                     if pid in table and table[pid][2] == start}
            roots = alive | {pid for pid in found[key] if pid in table}
            members = {pid: table[pid][2] for pid in roots}
            if roots:
                members.update(self._family(roots, table))
                first = first or str(app.get("name") or "aplicativo")
            self._members[key] = members
        return first

    def watch(self, load_apps, stop_event, interval=SAMPLE_SECONDS):
        """Laço da thread de fotografias, até `stop_event`."""
        while True:
            try:
                self.sample(load_apps())
            except Exception:
                LOG.exception("Failed to watch the open applications; trying again shortly")
            if stop_event.wait(interval):
                return
