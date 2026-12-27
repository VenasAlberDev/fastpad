"""Seção "Telas de login e bloqueio": a opção, a imagem de fundo e a tela de login, gravadas e mostradas."""
import unittest
from pathlib import Path
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config.store import STORE  # noqa: E402
from config_support import sample_config  # noqa: E402
from system import lock_service  # noqa: E402
from system.system_setup import LOGIN, LOGIN_OFF, LOGIN_ON_BUTTON, READY, State  # noqa: E402
from ui.config import screens_section, window as cg  # noqa: E402
from ui.gtk import GdkPixbuf, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None


class Secao(unittest.TestCase):
    def open(self, **config):
        gui_support.write_config(HOME, {**sample_config(), **config})
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        gui_support.wait_shown(self.e.win)
        return self.e

    def picture(self, name="praia.png"):
        path = Path(HOME) / name
        GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 40, 30).savev(str(path), "png", [], [])
        return path

    def test_comeca_desligada_e_grava_a_escolha(self):
        e = self.open()
        self.assertFalse(e.lock_screen.get_active())
        self.assertFalse(e.background_reset.get_sensitive())
        e.lock_screen.confirm()
        path = self.picture()
        e.use_background(path)
        self.assertEqual(e.background_name.get_text(), "praia.png")
        self.assertTrue(e.persist_changes())
        saved = STORE.load()
        self.assertEqual((saved["lock_screen"], saved["login_background"]), (True, str(path)))

    def test_cada_escolha_vale_na_hora_e_nao_leva_o_resto_junto(self):
        """A pessoa bloqueia com a janela aberta para ver como ficou."""
        e = self.open()
        e.debug.set_active(not e.debug.get_active())
        path = self.picture()
        e.use_background(path)
        e.lock_screen.confirm()
        saved = STORE.load()
        self.assertEqual((saved["lock_screen"], saved["login_background"]), (True, str(path)))
        self.assertNotEqual(saved["debug_logging"], e.debug.get_active())
        e.background_reset.clicked()
        self.assertEqual(STORE.load()["login_background"], "")
        self.assertTrue(e.persist_changes())
        self.assertEqual(STORE.load()["debug_logging"], e.debug.get_active())

    def test_escolhe_pelas_pastas(self):
        path = self.picture()
        e = self.open()

        def run(picker):
            picker.selected = path
            return Gtk.ResponseType.ACCEPT
        with mock.patch.object(screens_section.FilePicker, "run", run):
            e.background_button.clicked()
        self.assertEqual(e.login_background, str(path))

    def test_o_que_nao_e_imagem_e_recusado_e_a_anterior_fica(self):
        path = self.picture()
        e = self.open(login_background=str(path))
        other = Path(HOME) / "nota.txt"
        other.write_text("texto")
        e.use_background(other)
        self.assertEqual(e.login_background, str(path))
        self.assertIn("nota.txt", e.status.get_text())

    def test_volta_a_original_com_o_foco_num_botao_que_responde(self):
        e = self.open(login_background=str(self.picture()))
        e.background_reset.grab_focus()
        e.background_reset.clicked()
        self.assertEqual(e.collect_config()["login_background"], "")
        self.assertIs(e.win.get_focus(), e.background_button)

    def test_sem_o_bloqueio_do_cinnamon_a_opcao_se_apaga(self):
        with mock.patch.object(lock_service, "available", lambda: False):
            self.assertFalse(self.open().lock_screen.get_sensitive())

    def test_a_linha_da_tela_de_login_acompanha_o_sistema(self):
        e = self.open()
        self.assertFalse(e.login_button.get_mapped(), "o sistema do teste não tem LightDM")
        texts = []
        for choice in (LOGIN_OFF, LOGIN, LOGIN_ON_BUTTON):
            e.setup_state = State({LOGIN: READY}, "apt", False, choice)
            e.refresh_login_state()
            gui_support.pump_until(e.login_button.get_mapped)
            self.assertTrue(e.login_button.get_mapped())
            texts.append(e.login_state.get_text())
        self.assertEqual(len(set(texts)), 3)
        with mock.patch.object(e, "open_system_setup") as opened:
            e.login_button.clicked()
        opened.assert_called_once_with(only=(LOGIN,))


if __name__ == "__main__":
    unittest.main()
