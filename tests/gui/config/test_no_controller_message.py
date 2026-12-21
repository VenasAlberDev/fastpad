"""0.10.16 item 6: a mensagem inferior de ausência de controle não deve aparecer.

Teste comportamental: abre a GUI real sem nenhum controle e lê o rótulo de status.
Mensagens de erro reais (permissão/leitura) devem continuar existindo.
"""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from devices.identity import evdev  # noqa: E402
from ui.config import window as cg  # noqa: E402
from config_support import sample_config  # noqa: E402

cg.find_gamepad = lambda path=None: None  # nunca capturar um controle real


class NoControllerMessage(unittest.TestCase):
    def test_status_vazio_sem_controle(self):
        gui_support.write_config(HOME, sample_config())     # sem aplicativos há outro aviso ali
        editor = cg.Editor()
        try:
            gui_support.pump(300)
            self.assertEqual(editor.status.get_text(), "")
        finally:
            editor.win.destroy()

    def test_erro_real_de_leitura_continua_visivel(self):
        """Falha ao abrir o dispositivo ainda precisa informar o usuário."""
        class Boom(Exception):
            pass

        original = evdev.InputDevice if evdev else None
        if original is None:
            self.skipTest("evdev indisponível")

        def failing(path):
            raise PermissionError("sem permissão simulada")

        cg.find_gamepad = lambda path=None: "/dev/input/event-inexistente"
        evdev.InputDevice = failing
        try:
            editor = cg.Editor()
            try:
                gui_support.pump(200)
                self.assertIn("Não foi possível abrir o controle", editor.status.get_text())
            finally:
                editor.win.destroy()
        finally:
            evdev.InputDevice = original
            cg.find_gamepad = lambda path=None: None
