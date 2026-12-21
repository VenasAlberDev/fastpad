"""0.10.17: B / "Abrir Launcher" no configurador não podem ser recusados pelo lock do próprio configurador.

Evidência no log real (0.10.16): 12× "PROMPT lock denied reason=config-window-open / Launcher já está aberto".
"""
import subprocess
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from system import instance  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


class FakeProcess:
    def __init__(self, returncode=None):
        self.returncode = returncode

    def poll(self):
        return self.returncode


class OpenLauncherLock(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.lock_fd = instance.acquire_config_window_lock()      # como faz main()
        self.editor = cg.Editor()
        gui_support.pump(300)
        self.original_popen = subprocess.Popen

    def tearDown(self):
        subprocess.Popen = self.original_popen
        self.editor.win.destroy()
        instance.release_config_window_lock()

    def test_o_lock_comecou_ocupado(self):
        self.assertTrue(instance.config_window_is_open())

    def test_lock_liberado_no_momento_em_que_o_launcher_e_iniciado(self):
        seen = []

        def popen(command, *args, **kwargs):
            seen.append(instance.config_window_is_open())          # o filho veria isto
            return FakeProcess(None)
        subprocess.Popen = popen
        self.editor.open_launcher()
        self.assertEqual(seen, [False], "o Launcher filho seria recusado: configurador ainda segura o lock")

    def test_se_o_launcher_falha_o_configurador_retoma_o_lock(self):
        subprocess.Popen = lambda *a, **k: FakeProcess(1)
        self.editor.open_launcher()
        gui_support.pump_until(lambda: "Não foi possível" in self.editor.status.get_text(), 2500)
        self.assertTrue(instance.config_window_is_open(), "janela continua aberta: hotkeys globais devem continuar bloqueados")

    def test_se_popen_levanta_erro_o_lock_volta(self):
        def boom(*a, **k):
            raise OSError("sem executável")
        subprocess.Popen = boom
        self.editor.open_launcher()
        self.assertTrue(instance.config_window_is_open())
        self.assertIn("Não foi possível abrir o Launcher", self.editor.status.get_text())

    def test_launcher_ja_aberto_mantem_configurador_com_lock(self):
        subprocess.Popen = lambda *a, **k: FakeProcess(3)
        self.editor.open_launcher()
        gui_support.pump_until(lambda: "já está aberto" in self.editor.status.get_text(), 2500)
        self.assertTrue(instance.config_window_is_open())
