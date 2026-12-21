"""0.10.17: clicar em "Opção Inicial" deve listar TODAS as opções (antes o popover abria vazio, 70x46 px)."""
import shutil
import subprocess
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from gi.repository import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "Heroic",
    "applications": [{"name": "Heroic", "command": "/bin/true", "arguments": ""},
                     {"name": "Steam (Big Picture)", "command": "/bin/true", "arguments": ""},
                     {"name": "Terceiro", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def root_center(widget, _window=None):
    """Centro do widget em coordenadas da tela (vale também para widgets dentro de popovers)."""
    gdk_window = widget.get_window()
    origin = gdk_window.get_origin()
    ox, oy = (origin[1], origin[2]) if len(origin) == 3 else origin
    alloc = widget.get_allocation()
    return ox + alloc.x + alloc.width // 2, oy + alloc.y + alloc.height // 2


@unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
class InitialOptionDropdown(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.editor = cg.Editor()
        gui_support.pump(500)
        self.combo = self.editor.default_combo

    def tearDown(self):
        self.editor.win.destroy()

    def real_click(self, widget):
        x, y = root_center(widget, self.editor.win)
        subprocess.run(["xdotool", "mousemove", str(x), str(y), "click", "1"], check=True)
        gui_support.pump(400)

    def test_clique_do_mouse_lista_todas_as_opcoes(self):
        self.real_click(self.combo)
        popover = self.combo.popover
        self.assertTrue(popover.get_visible())
        self.assertEqual([b.get_label() for b in self.combo.option_buttons],
                         ["Heroic", "Steam (Big Picture)", "Terceiro"])
        self.assertTrue(all(b.get_mapped() for b in self.combo.option_buttons),
                        "opções existem mas não estão visíveis: popover vazio")
        self.assertGreaterEqual(popover.get_allocated_height(), 3 * 38)
        self.assertGreaterEqual(popover.get_allocated_width(), 200)

    def test_escolher_com_o_mouse_a_segunda_opcao(self):
        self.real_click(self.combo)
        self.real_click(self.combo.option_buttons[1])
        self.assertEqual(self.combo.get_active(), 1)
        self.assertEqual(self.combo.value_label.get_text(), "Steam (Big Picture)")
        self.assertFalse(self.combo.popover.get_visible())
        self.assertEqual(self.editor.collect_config()["default_application"], "Steam (Big Picture)")

    def test_opcoes_novas_aparecem_sem_reabrir_a_janela(self):
        self.editor.store.append(["Quarto", "/bin/true", "", "", False, False, "",  # 7ª coluna: controles do início automático
                                  {"shortcut_keys": [], "shortcut_buttons": []}])   # 8ª: atalhos próprios
        self.editor.refresh_combo()
        self.real_click(self.combo)
        self.assertEqual(len(self.combo.option_buttons), 4)
        self.assertTrue(all(b.get_mapped() for b in self.combo.option_buttons))

    def test_abrir_pelo_controle_continua_funcionando(self):
        self.combo.show_options()
        gui_support.pump(300)
        self.assertTrue(all(b.get_mapped() for b in self.combo.option_buttons))
        self.assertTrue(self.combo.navigate_popup("down", self.editor.win))
