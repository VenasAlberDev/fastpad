"""Base dos testes das abas e das categorias do Launcher."""
import types
import unittest
from unittest import mock

import gui_support

gui_support.bootstrap()

from evdev import ecodes  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from launcher import app_actions  # noqa: E402
import monitor_main  # noqa: E402
from ui.launcher import screen as screen_module, window as launcher_window  # noqa: E402

monitor_main.initialize_runtime_dependencies()

A, B, X, Y, LB, RB, LT, RT = 304, 305, 307, 308, 310, 311, 312, 313
CATEGORIES = [{"id": "launchers", "name": "Launchers", "icon": "input-gaming"},
              {"id": "g", "name": "Jogos", "icon": "applications-games"}, {"id": "v", "name": "Vídeos", "icon": ""},
              {"id": "z", "name": "Vazia", "icon": "nao-existe"}]
APPS = [{"name": "Um", "command": "/bin/um", "tab": "g"}, {"name": "Filme", "command": "/bin/filme", "tab": "v"},
        {"name": "Dois", "command": "/bin/dois", "tab": "g"}, {"name": "Série", "command": "/bin/serie", "tab": "v"},
        {"name": "Solto", "command": "/bin/solto"}]


def key(code, value=1):
    return types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value)


class Finished:
    returncode = 0

    def poll(self):
        return 0


class TabsCase(unittest.TestCase):
    def setUp(self):
        self.running = set()
        for name, value in (("launch", lambda _app: True), ("bring_to_front", lambda _app, **_options: True),
                            ("running_indices", lambda _apps: set(self.running))):
            patch = mock.patch.object(app_actions, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def make(self, screens=screen_module.SCREENS, mode="gamepad", size=(900, 550), **config):
        write_config({**sample_config(), "applications": APPS, "launcher_tabs": CATEGORIES, "default_application": "Um",
                      "confirm_before_launch": True, "mouse_pad_combo": [316, 308], **config})
        with mock.patch.object(screen_module, "SCREENS", tuple(screens)), \
                mock.patch.object(launcher_window, "launcher_window_size", lambda *_args: size):
            dialog = launcher_window.ControllerDialog(None, STORE.load(), initial_input_mode=mode)
        dialog._ask_windows = lambda *_args: None           # sem janelas nem servidor
        self.addCleanup(lambda: dialog.closed or dialog.close())
        dialog.show()
        gui_support.wait_shown(dialog.window)
        dialog.window.is_active = lambda: True
        return dialog

    def send(self, dialog, code, value=1):
        dialog.window_has_focus = True          # o Xvfb, sem gerenciador de janelas, o tira quando quer
        dialog.process_event(key(code, value))

    def tap(self, dialog, *codes):
        """Aperta todos, em ordem, e solta."""
        for value in (1, 0):
            for code in codes:
                self.send(dialog, code, value)
        gui_support.pump(80)

    def settled(self, dialog, mode):
        self.assertTrue(gui_support.pump_until(lambda: dialog.mode == mode and not dialog.view_transitioning), dialog.mode)

    def shown(self, dialog):
        return [button.app_name for button in dialog.app_buttons if button.get_mapped()]

    def place(self, dialog):
        """(categoria, cartão, onde está o foco)"""
        name = dialog.apps[dialog.selection]["name"] if dialog.card_indices else None
        return dialog.category.name, name, dialog.focus_target
