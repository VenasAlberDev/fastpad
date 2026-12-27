"""Preparar o sistema por cima do Launcher, na primeira vez que o AppImage abre com algo faltando."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gui_support

gui_support.bootstrap()

import setup_support  # noqa: E402
from launcher_tabs_support import TabsCase  # noqa: E402
from system import instance, system_setup  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402


class Running:
    returncode = None

    def poll(self):
        return None


class SetupOffer(TabsCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.system = setup_support.bare_system(Path(folder.name) / "raiz")
        mark = Path(folder.name) / "oferecida"
        self.started = []
        for patch in (mock.patch.dict(os.environ, FASTPAD_SYSTEM_ROOT=str(self.system), APPDIR="/tmp/.mount_x"),
                      mock.patch.object(system_setup, "_offered_mark", lambda: mark),
                      mock.patch.object(launcher_window, "SETUP_OFFER_MS", 50),
                      mock.patch.object(instance, "start", lambda command: self.started.append(command) or Running())):
            patch.start()
            self.addCleanup(patch.stop)

    def test_falta_algo_abre_por_cima_com_o_launcher_embaixo(self):
        dialog = self.make(mode="keyboard")
        self.assertTrue(gui_support.pump_until(lambda: self.started))
        self.assertIn(instance.SETUP_OPTION, self.started[0])
        self.assertTrue(dialog.app_editor_active)
        self.assertFalse(dialog.closed)

    def not_offered(self):
        self.make()
        gui_support.pump(300)
        self.assertEqual(self.started, [])

    def test_ja_oferecida_nao_volta(self):
        system_setup.mark_offered()
        self.not_offered()

    def test_com_tudo_instalado_nao_abre(self):
        setup_support.prepared_system(self.system)
        self.not_offered()

    def test_fora_do_appimage_nao_abre(self):
        os.environ.pop("APPDIR")
        self.not_offered()


if __name__ == "__main__":
    unittest.main()
