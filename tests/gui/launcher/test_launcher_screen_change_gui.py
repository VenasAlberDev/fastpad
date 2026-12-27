"""As telas mudam com o Launcher aberto: ele fica do tamanho da tela nova, no meio dela, no mesmo lugar em que a pessoa estava."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from ui.common import screen_follow  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
NORMAL, SMALL = (900, 550), (640, 400)


class ScreenChange(unittest.TestCase):
    def setUp(self):
        self.size = NORMAL
        patch = mock.patch.object(launcher_window, "launcher_window_size", lambda *_screen: self.size)
        patch.start()
        self.addCleanup(patch.stop)
        with mock.patch.object(launcher_window.ControllerDialog, "start_gamepads", lambda dialog: None):
            self.dialog = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="keyboard")
            self.dialog.show()
        self.addCleanup(lambda: self.dialog.closed or self.dialog.close())
        gui_support.wait_shown(self.dialog.window)

    def change_to(self, size):
        """As telas mudaram, e nela cabe um Launcher de `size`."""
        self.size = size
        self.dialog.window.move(0, 0)
        gui_support.pump(50)
        self.dialog.window.get_screen().emit("monitors-changed")

    def settled(self, size):
        window, area = self.dialog.window, screen_follow.work_area()
        (x, y), (width, height) = window.get_position(), window.get_size()
        return ((width, height) == size and not self.dialog.view_transitioning
                and abs(x + width / 2 - area.x - area.width / 2) <= 2 and abs(y + height / 2 - area.y - area.height / 2) <= 2)

    def assert_settles(self, size):
        self.assertTrue(gui_support.pump_until(lambda: self.settled(size), 4000),
                        (self.dialog.window.get_size(), self.dialog.window.get_position()))

    def show_tab(self, name):
        self.dialog.show_screen(next(each for each in self.dialog.screens if each.id == name))

    def test_encolhe_e_volta_a_crescer_na_mesma_aba(self):
        self.show_tab("programs")
        for size in (SMALL, NORMAL):
            with self.subTest(size=size):
                self.change_to(size)
                self.assert_settles(size)
                self.assertEqual((self.dialog.screen.id, self.dialog.mode), ("programs", "programs"))
                self.assertEqual(self.dialog.sizes.compact, size == SMALL)

    def test_o_aplicativo_escolhido_continua_e_o_cartao_dele_fica_no_centro(self):
        self.dialog.move_toward("right")
        chosen = self.dialog.selection
        self.change_to(SMALL)
        self.assert_settles(SMALL)
        dialog = self.dialog
        self.assertEqual((dialog.selection, dialog.focus_target), (chosen, "apps"))
        self.assertEqual(dialog.card_canvas.child_get_property(dialog.app_buttons[chosen], "x"),
                         (dialog.card_viewport_width - dialog.card_width) // 2)

    def test_do_mesmo_tamanho_so_vai_para_o_meio_sem_refazer_a_tela(self):
        content = self.dialog.screen_stack
        self.change_to(NORMAL)
        self.assert_settles(NORMAL)
        self.assertIs(self.dialog.screen_stack, content)

    def test_na_confirmacao_a_pergunta_continua(self):
        self.dialog.current_app = self.dialog.apps[0]
        self.dialog.render_confirmation()
        self.assertTrue(gui_support.pump_until(lambda: self.dialog.mode == "confirm" and not self.dialog.view_transitioning))
        self.change_to(SMALL)
        self.assert_settles(SMALL)
        self.assertEqual(self.dialog.mode, "confirm")

    def test_fechado_ninguem_mais_ouve(self):
        screen = self.dialog.window.get_screen()
        self.change_to(SMALL)
        self.dialog.close()
        screen.emit("monitors-changed")
        gui_support.pump(500)
        self.assertEqual(self.dialog.window_size, NORMAL)


if __name__ == "__main__":
    unittest.main()
