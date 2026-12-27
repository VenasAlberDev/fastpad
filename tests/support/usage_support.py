"""Uso do sistema e programas falsos, no lugar da medição."""
from __future__ import annotations

from system.usage import rules
from system.usage.program_rules import ProgramUse
from system.window_control import OpenWindow

GIB = 1024 ** 3
FULL = rules.Usage(
    cpu=rules.Cpu(23.4, 49.0, 3.42e9), memory=rules.Memory(int(4.2 * GIB), int(15.4 * GIB), GIB // 10, 16 * GIB),
    gpus=(rules.Gpu("Intel", 12.0, approximate=True),
          rules.Gpu("NVIDIA GeForce GTX 1650", 95.0, False, 3 * GIB, 4 * GIB, 78.0)),
    disks=(rules.Disk("/", 782 * GIB, 938 * GIB), rules.Disk("/mnt/jogos", 100 * GIB, 400 * GIB)),
    disk_flow=rules.Flow(3.1 * 1024 ** 2, 296000), network=rules.Flow(1.5 * 1024 ** 2, 3900))
WINDOWS = [OpenWindow(1, "Xed", "xed", "lista.txt", 0), OpenWindow(2, "firefox", "Navigator", "Notícias", 0),
           OpenWindow(3, "firefox", "Navigator", "Outra janela", 1), OpenWindow(4, "steam_app_7", "steam_app_7", "Hades II", 0)]
NUMBERS = {"xed": ProgramUse(1.0, 90 * 1024 ** 2, {101: 1}, 0.0), "firefox": ProgramUse(12.0, int(2.2 * GIB), {102: 1, 103: 1}, 8.0),
           "steam_app_7": ProgramUse(31.0, GIB, {104: 1}, 87.0)}


class FixedUsage:
    """Mede uma vez só, na hora. `current` é o último criado para o sistema, e `programs`, para os programas."""

    usage, numbers = FULL, NUMBERS
    current = programs = None

    def __init__(self, on_usage, reader=None, _interval=None):
        self.on_usage, self.reader, self.running, self.paused = on_usage, reader, False, False
        if reader is None:
            FixedUsage.current = self
        else:
            FixedUsage.programs = self

    def start(self):
        self.running = True
        self.on_usage(self.usage if self.reader is None else self.numbers)

    def stop(self):
        self.running = False

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False


def fake_windows(dialog, windows=WINDOWS):
    """As janelas de mentira no lugar do servidor X. Devolve (lista viva das janelas, pedidos de fechar)."""
    found, asked = list(windows), []

    def ask(name, *arguments):
        if name == "windows":
            return list(found)
        if name == "close_window":
            asked.append(arguments[0])
        return {"process_of": 100 + arguments[0] if arguments else None, "current_desktop": 0}.get(name)
    dialog._ask_windows = ask
    return found, asked
