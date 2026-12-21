"""As duas telas abrem visíveis e com a própria folha de estilo (beta.11: substitui a procura por
`theme.install(...)` e `self.win.show_all()` no código-fonte).

As cores conferidas existem só na folha de cada tela, para uma não valer pela outra no mesmo processo.
"""
import unittest

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []


def has_color(widget, name):
    return widget.get_style_context().lookup_color(name)[0]


class WindowSetup(unittest.TestCase):
    def test_configurador_abre_na_tela_com_a_propria_folha(self):
        write_config(sample_config())
        editor = cg.Editor()
        self.addCleanup(editor.win.destroy)
        gui_support.wait_shown(editor.win)
        self.assertTrue(has_color(editor.win, "app_control_background"), "a folha do configurador não foi aplicada")

    def test_configurador_cabe_na_area_util_do_monitor_e_abre_no_centro(self):
        """Beta.13: substitui a busca de `get_monitor_workarea` e `WindowPosition.CENTER` no código."""
        write_config(sample_config())
        editor = cg.Editor()
        self.addCleanup(editor.win.destroy)
        gui_support.wait_shown(editor.win)
        gui_support.pump(200)
        screen = editor.win.get_screen()
        area = screen.get_monitor_workarea(screen.get_monitor_at_window(editor.win.get_window()))
        frame = editor.win.get_window().get_frame_extents()
        self.assertLessEqual((frame.width, frame.height), (area.width, area.height))
        self.assertGreaterEqual(frame.width, min(760, area.width))
        center_x, center_y = frame.x + frame.width / 2, frame.y + frame.height / 2
        self.assertAlmostEqual(center_x, area.x + area.width / 2, delta=2)
        self.assertAlmostEqual(center_y, area.y + area.height / 2, delta=2)

    def test_launcher_abre_na_tela_com_a_propria_folha(self):
        dialog = launcher_window.ControllerDialog(None, dict(sample_config()))
        self.addCleanup(lambda: dialog.closed or dialog.close())
        dialog.show()
        gui_support.wait_shown(dialog.window)
        self.assertTrue(has_color(dialog.window, "app_choice_background"), "a folha do Launcher não foi aplicada")
