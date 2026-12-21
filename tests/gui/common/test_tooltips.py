"""0.10.19: com o ponteiro invisível (modo controle) nenhuma tooltip pode aparecer sob ele."""
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.common import app_identity  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from input import mode as im  # noqa: E402
from gi.repository import Gdk, Gtk  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
CONFIG = dict(sample_config())
CONFIG["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""}]


def tooltips_enabled():
    return bool(Gtk.Settings.get_default().get_property("gtk-enable-tooltips"))


class Helper(unittest.TestCase):
    def tearDown(self):
        app_identity.set_tooltips_enabled(Gtk, True)

    def test_helper_liga_e_desliga(self):
        app_identity.set_tooltips_enabled(Gtk, False)
        self.assertFalse(tooltips_enabled())
        app_identity.set_tooltips_enabled(Gtk, True)
        self.assertTrue(tooltips_enabled())

    def test_desligar_esconde_a_tooltip_que_ja_estava_visivel(self):
        window = Gtk.Window(type=Gtk.WindowType.POPUP)
        window.set_type_hint(Gdk.WindowTypeHint.TOOLTIP)
        window.show()
        gui_support.pump(100)
        self.assertTrue(window.get_visible())
        app_identity.set_tooltips_enabled(Gtk, False)
        self.assertFalse(window.get_visible())
        window.destroy()


class LauncherTooltips(unittest.TestCase):
    def setUp(self):
        self.dialogs = []

    def tearDown(self):
        for d in self.dialogs:
            if not d.closed:
                d.close()
        app_identity.set_tooltips_enabled(Gtk, True)

    def make(self, mode):
        d = launcher_window.ControllerDialog(None, dict(CONFIG), initial_input_mode=mode)
        d.show()
        gui_support.pump(300)
        self.dialogs.append(d)
        return d

    def test_aberto_pelo_controle_nao_tem_tooltips(self):
        self.make(im.GAMEPAD)
        self.assertFalse(tooltips_enabled())

    def test_aberto_pelo_teclado_tem_tooltips(self):
        self.make(im.KEYBOARD)
        self.assertTrue(tooltips_enabled())

    def test_movimento_real_do_mouse_reativa_e_controle_desativa(self):
        d = self.make(im.GAMEPAD)
        d.window_has_focus = True       # o Launcher ignora o controle sem foco (como nos outros testes de modo)
        d.on_mouse_motion(None, types.SimpleNamespace(x_root=10, y_root=10))
        d.on_mouse_motion(None, types.SimpleNamespace(x_root=90, y_root=10))
        gui_support.pump(100)
        self.assertTrue(tooltips_enabled(), "o mouse voltou: as tooltips voltam")
        d.process_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=d.button_mapping["dpad_left"], value=1))
        gui_support.pump(200)
        self.assertFalse(tooltips_enabled(), "o controle voltou: ponteiro escondido, sem tooltips")

    def test_tremor_do_ponteiro_nao_reativa_as_tooltips(self):
        d = self.make(im.GAMEPAD)
        for i in range(20):
            d.on_mouse_motion(None, types.SimpleNamespace(x_root=100 + i % 2, y_root=100))
        gui_support.pump(100)
        self.assertFalse(tooltips_enabled())

    def test_tecla_do_teclado_reativa(self):
        d = self.make(im.GAMEPAD)
        d.on_key(None, types.SimpleNamespace(keyval=Gdk.KEY_Right, state=Gdk.ModifierType(0)))
        gui_support.pump(100)
        self.assertTrue(tooltips_enabled())

    def test_fechar_restaura_as_tooltips(self):
        d = self.make(im.GAMEPAD)
        self.assertFalse(tooltips_enabled())
        d.close()
        self.assertTrue(tooltips_enabled(), "o monitor continua vivo: não pode ficar com tooltips desligadas")


class EditorTooltips(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)

    def tearDown(self):
        app_identity.set_tooltips_enabled(Gtk, True)

    def open(self, mode):
        e = cg.Editor(input_mode=mode)
        gui_support.pump(400)
        return e

    def test_aberto_pelo_controle_nao_tem_tooltips(self):
        e = self.open("gamepad")
        try:
            self.assertFalse(tooltips_enabled())
        finally:
            e.win.destroy()

    def test_aberto_pelo_mouse_tem_tooltips(self):
        e = self.open("keyboard")
        try:
            self.assertTrue(tooltips_enabled())
        finally:
            e.win.destroy()

    def test_alternancia_de_modo_liga_e_desliga(self):
        e = self.open("keyboard")
        try:
            e.keyboard_mouse_active = False
            gui_support.pump(150)
            self.assertFalse(tooltips_enabled())
            e.on_mouse_motion(None, types.SimpleNamespace(x_root=5, y_root=5))
            e.on_mouse_motion(None, types.SimpleNamespace(x_root=80, y_root=5))
            gui_support.pump(150)
            self.assertTrue(tooltips_enabled())
        finally:
            e.win.destroy()

    def test_fechar_a_janela_restaura(self):
        e = self.open("gamepad")
        self.assertFalse(tooltips_enabled())
        e.win.destroy()
        self.assertTrue(tooltips_enabled())
