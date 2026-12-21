"""A versão aparece no canto inferior esquerdo das janelas e dos diálogos próprios do programa."""
import os
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from app_info import APP_VERSION  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import sample_config  # noqa: E402
from ui.common import widgets  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as config_window  # noqa: E402
from ui.config.onscreen_keyboard import OnScreenKeyboard  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from ui.gtk import GLib, Gtk  # noqa: E402


def screenshot(window, name):
    folder = os.environ.get("GAMEPAD_TEST_SCREENSHOTS")
    if folder:
        surface = window.get_window()
        from ui.gtk import Gdk
        Gdk.pixbuf_get_from_window(surface, 0, 0, surface.get_width(), surface.get_height()).savev(
            f"{folder}/{name}.png", "png", [], [])


class VersionLabel(unittest.TestCase):
    def setUp(self):
        config_window.find_gamepad = lambda path=None: None
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, sample_config())

    def check_corner(self, window, label, name):
        gui_support.pump(400)
        screenshot(window, name)
        self.assertEqual(label.get_text(), f"v{APP_VERSION}")
        self.assertTrue(label.get_mapped())
        content = window.get_child()
        area = content.get_allocation()
        x, y = label.translate_coordinates(content, 0, 0)
        self.assertLessEqual(x, 40)
        self.assertLessEqual(area.height - (y + label.get_allocated_height()), 60)

    def test_launcher_nas_duas_telas(self):
        dialog = launcher_window.ControllerDialog(None, STORE.load(), initial_input_mode="keyboard")
        self.addCleanup(dialog.close)
        dialog.show()
        self.check_corner(dialog.window, dialog.version_label, "launcher")
        self.check_hint_is_clear(dialog)
        dialog.current_app = dialog.apps[0]
        dialog.render_confirmation()
        gui_support.pump(500)
        self.check_corner(dialog.window, dialog.version_label, "confirmacao")
        self.check_hint_is_clear(dialog)

    def check_hint_is_clear(self, dialog):
        """O rótulo não cobre o texto da legenda de baixo."""
        content = dialog.window.get_child()
        hint, label = dialog.hint_label, dialog.version_label
        ink, _logical = hint.get_layout().get_pixel_extents()
        offset_x, offset_y = hint.get_layout_offsets()
        origin = hint.get_allocation()
        hx, hy = hint.translate_coordinates(content, offset_x - origin.x + ink.x, offset_y - origin.y + ink.y)
        x, y = label.translate_coordinates(content, 0, 0)
        self.assertTrue(x + label.get_allocated_width() <= hx or y >= hy + ink.height,
                        f"versão ({x},{y}) sobre a legenda ({hx},{hy},{ink.height})")

    def test_configuracoes_e_dialogos(self):
        editor = config_window.Editor()
        self.addCleanup(editor.win.destroy)
        self.check_corner(editor.win, editor.version_label, "config")
        for name, build in (
                ("iniciador", lambda: editor.build_app_dialog(("App", "app", ""))),
                ("remapear", editor.build_remap_dialog),
                ("ajuda", editor.build_help_dialog),
                ("teclado", lambda: OnScreenKeyboard(editor.win, Gtk.Entry()))):
            with self.subTest(name):
                dialog = build()
                self.addCleanup(dialog.destroy)
                dialog.show_all()
                self.check_corner(dialog, dialog.version_label, name)
                self.assertNotIn(dialog.version_label, dialog.get_action_area().get_children())

    def test_capturas_de_botao_e_de_tecla(self):
        editor = config_window.Editor()
        self.addCleanup(editor.win.destroy)
        dialog = editor.prepare_remap_dialog()
        self.addCleanup(dialog.destroy)
        gui_support.pump(200)
        for name, begin, attribute in (
                ("captura-botao", editor._begin_button_capture, "capture_dialog"),
                ("captura-tecla", editor._begin_keyboard_capture, "keyboard_capture_dialog")):
            seen = []

            def look():
                capture = getattr(editor, attribute)
                seen.append((capture.version_label.get_text(), capture.version_label.get_mapped()))
                screenshot(capture, name)
                capture.response(Gtk.ResponseType.CANCEL)
                return GLib.SOURCE_REMOVE
            GLib.timeout_add(400, look)
            begin("confirm")
            self.assertEqual(seen, [(f"v{APP_VERSION}", True)], name)

    def test_texto_vem_da_fonte_unica(self):
        with mock.patch.object(widgets, "APP_VERSION", "9.9.9"):
            label = widgets.version_label()
        self.assertIsInstance(label, Gtk.Label)
        self.assertEqual(label.get_text(), "v9.9.9")
