"""O Launcher que ocupou uma tela pequena inteira volta ao tamanho dele na seguinte, com um gerenciador de janelas de verdade."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
import window_support  # noqa: E402
from config_support import sample_config  # noqa: E402
from system.window_control import WindowControl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()


class FilledScreen(unittest.TestCase):
    def test_a_tela_cheia_que_o_gerenciador_deu_nao_passa_para_a_tela_seguinte(self):
        control = WindowControl()
        self.addCleanup(control.close)
        window_support.start_window_manager(control)
        with mock.patch.object(launcher_window, "launcher_window_size", lambda *_screen: (900, 550)), \
                mock.patch.object(launcher_window.ControllerDialog, "start_gamepads", lambda dialog: None):
            dialog = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="keyboard")
            self.addCleanup(lambda: dialog.closed or dialog.close())
            dialog.show()
            gui_support.wait_shown(dialog.window)
            state = lambda: dialog.window.get_window().get_state()  # noqa: E731
            full = launcher_window.Gdk.WindowState.FULLSCREEN
            dialog.window.fullscreen()          # no Cinnamon, quem o faz é o Muffin, quando a janela sem borda cobre a tela; sem ele, não acontece
            self.assertTrue(gui_support.pump_until(lambda: state() & full, 4000), "sem isto, o teste não prova nada")
            dialog.window.get_screen().emit("monitors-changed")
            self.assertTrue(gui_support.pump_until(lambda: not state() & full and dialog.window.get_size() == (900, 550), 4000),
                            (state(), dialog.window.get_size()))
            gui_support.pump(300)
            self.assertEqual(tuple(dialog.window.get_size()), (900, 550))


if __name__ == "__main__":
    unittest.main()
