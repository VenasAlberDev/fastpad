"""A janela do Launcher tem sempre a mesma largura, e nada dos cartões aparece fora da área deles."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from launcher import app_actions  # noqa: E402
import monitor_main  # noqa: E402
from ui.gtk import Gdk  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

monitor_main.initialize_runtime_dependencies()


class Width(unittest.TestCase):
    def setUp(self):
        self.running = set()
        patch = mock.patch.object(app_actions, "running_indices", lambda _apps: set(self.running))
        patch.start()
        self.addCleanup(patch.stop)

    def make(self, count, size=(900, 550)):
        write_config({**sample_config(), "default_application": "A0",
                      "applications": [{"name": f"A{n}", "command": f"/bin/a{n}"} for n in range(count)]})
        with mock.patch.object(launcher_window, "launcher_window_size", lambda *_args: size):
            dialog = launcher_window.ControllerDialog(None, STORE.load(), initial_input_mode="gamepad")
        self.addCleanup(lambda: dialog.closed or dialog.close())
        dialog.show()
        gui_support.wait_shown(dialog.window)
        return dialog

    def test_mesma_largura_com_poucos_ou_muitos_aplicativos(self):
        for count in (0, 1, 4, 12):
            dialog = self.make(count)
            widths = {dialog.window.get_allocated_width()}
            for _step in range(3):
                dialog.move_toward("right")
                gui_support.pump(120)
                widths.add(dialog.window.get_allocated_width())
            self.assertEqual(widths, {900}, f"{count} aplicativos")
            dialog.close()

    def test_todo_passo_anda_a_mesma_distancia_e_para_no_centro(self):
        dialog = self.make(5)
        place = lambda index: dialog.card_canvas.child_get_property(dialog.app_buttons[index], "x")  # noqa: E731
        center = (dialog.card_viewport_width - dialog.card_width) // 2
        for direction, targets in (("right", (1, 2, 3, 4, 4)), ("left", (3, 2, 1, 0, 0))):
            for index in targets:
                before, last = place(index), dialog.selection
                dialog.move_toward(direction)
                self.assertTrue(gui_support.pump_until(lambda: dialog.card_animation_state is None))
                self.assertEqual((dialog.selection, place(index)), (index, center))
                self.assertEqual(abs(before - center), dialog.card_step * abs(index - last), "na ponta, nada anda")

    def test_cabe_na_janela_minima(self):
        dialog = self.make(12, size=(640, 400))
        self.assertEqual(dialog.window.get_allocated_width(), 640)

    def test_nada_dos_cartoes_fora_da_area_em_nenhum_quadro(self):
        """Com um aplicativo aberto fora da área: ele flutua, e aparecia e sumia na margem."""
        self.running = {0}
        dialog = self.make(4)
        area = dialog.card_viewport
        left, top = area.translate_coordinates(dialog.window, 0, 0)
        right = left + area.get_allocated_width()
        margins = ((0, left), (right, dialog.window.get_allocated_width() - right))
        self.assertGreater(min(width for _x, width in margins), 10)

        def drawn():
            """Cores que há nas margens, na altura dos cartões."""
            colors = set()
            for x, width in margins:
                picture = Gdk.pixbuf_get_from_window(dialog.window.get_window(), x, top + 60, width, 100)
                data, stride, channels = picture.get_pixels(), picture.get_rowstride(), picture.get_n_channels()
                colors |= {data[y * stride + column * channels:][:3] for y in range(0, 100, 7) for column in range(width)}
            return colors
        for direction in ("right", "right", "right", "left", "left", "left"):
            dialog.move_toward(direction)
            for _frame in range(20):
                gui_support.pump(16)
                self.assertEqual(len(drawn()), 1, f"algo além do fundo na margem, indo para {direction}")


if __name__ == "__main__":
    unittest.main()
