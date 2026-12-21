"""Timers e ponteiro compartilhados pelas duas telas (GTK real no Xvfb)."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from config_support import sample_config  # noqa: E402
from ui.common import timers  # noqa: E402
from ui.common.pointer import PointerVisibility  # noqa: E402
from ui.gtk import Gdk, GLib, Gtk  # noqa: E402


class Timers(unittest.TestCase):
    def test_cancela_e_devolve_none(self):
        fired = []
        source = GLib.timeout_add(10, fired.append, 1)
        self.assertIsNone(timers.cancel(source))
        gui_support.pump(60)
        self.assertEqual(fired, [])

    def test_sem_fonte_ou_com_fonte_ja_disparada_nao_falha(self):
        self.assertIsNone(timers.cancel(None))
        source = GLib.idle_add(lambda: GLib.SOURCE_REMOVE)
        gui_support.pump(30)
        self.assertIsNone(timers.cancel(source))


class Pointer(unittest.TestCase):
    def setUp(self):
        self.window = Gtk.Window()
        self.button = Gtk.Button(label="x")
        self.window.add(self.button)
        self.window.show_all()
        gui_support.pump(80)
        self.alive = True
        self.pointer = PointerVisibility(self.window, lambda: self.alive, lambda: self.alive)

    def tearDown(self):
        self.window.destroy()

    def cursor(self):
        return self.window.get_window().get_cursor()

    def test_esconde_no_ciclo_seguinte_e_volta_na_hora(self):
        self.pointer.hide()
        self.assertFalse(self.pointer.hidden)
        gui_support.pump(30)
        self.assertTrue(self.pointer.hidden)
        self.assertEqual(self.cursor().get_cursor_type(), Gdk.CursorType.BLANK_CURSOR)
        self.pointer.show()
        self.assertFalse(self.pointer.hidden)
        self.assertIsNone(self.cursor())

    def test_tela_fechando_nao_mexe_no_ponteiro(self):
        self.pointer.hide()
        self.alive = False          # fechou entre o pedido e o ciclo seguinte
        gui_support.pump(30)
        self.assertFalse(self.pointer.hidden)
        self.pointer.hide()
        self.assertFalse(self.pointer.hide_queued)


class ConfiguratorPointer(unittest.TestCase):
    def test_some_com_o_controle_e_volta_com_o_mouse(self):
        cg.find_gamepad = lambda path=None: None
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, sample_config())
        editor = cg.Editor()
        gui_support.pump(200)
        try:
            editor.hide_pointer_from_controller()
            gui_support.pump(50)
            self.assertTrue(editor.pointer.hidden)
            editor.on_mouse_motion()
            self.assertFalse(editor.pointer.hidden)
        finally:
            editor.win.destroy()
