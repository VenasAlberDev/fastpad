"""0.10.18: Ajuda no tema do app (contraste alto, mesma escala de espaçamento), com teclado e controle."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.common import dialogs  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
    "keyboard_mapping": {"edit": "e", "settings": "F2"},
}
DIALOG_BACKGROUND = (0x15, 0x1b, 0x24)      # #151b24 (CSS do tema)


def luminance(rgb):
    channels = [c / 255.0 if isinstance(c, int) else c for c in rgb]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground, background):
    a, b = luminance(foreground), luminance(background)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def all_labels(widget):
    found = [widget] if isinstance(widget, Gtk.Label) else []
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            found.extend(all_labels(child))
    return found


class Help(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        gui_support.pump(400)
        self.dialog = self.e.build_help_dialog()
        self.dialog.show_all()
        gui_support.pump(400)

    def tearDown(self):
        self.dialog.destroy()
        self.e.win.destroy()

    def test_todo_texto_tem_contraste_minimo_de_7_para_1(self):
        for label in all_labels(self.dialog.get_content_area()):
            if not label.get_text():
                continue
            color = label.get_style_context().get_color(Gtk.StateFlags.NORMAL)
            ratio = contrast((color.red, color.green, color.blue), DIALOG_BACKGROUND)
            self.assertGreaterEqual(ratio, 7.0, f"“{label.get_text()[:30]}” contraste {ratio:.1f}:1")

    def test_botao_fechar_segue_o_tema(self):
        buttons = self.dialog.get_action_area().get_children()
        self.assertEqual([b.get_label() for b in buttons], ["Fechar"])
        color = buttons[0].get_style_context().get_color(Gtk.StateFlags.NORMAL)
        self.assertGreaterEqual(contrast((color.red, color.green, color.blue), (0x33, 0x41, 0x55)), 7.0)

    def test_tem_secoes_de_teclado_e_controle(self):
        texts = [l.get_text() for l in all_labels(self.dialog.get_content_area())]
        self.assertIn("Teclado", texts)
        self.assertIn("Controle", texts)

    def test_mostra_as_teclas_definidas(self):
        texts = [l.get_text() for l in all_labels(self.dialog.get_content_area())]
        self.assertIn("E", texts)           # Editar iniciador = e
        self.assertIn("F2", texts)          # Configurações = F2
        self.assertIn("ENTER", texts)
        self.assertIn("A", texts)           # confirmar no controle

    def test_segue_a_escala_de_espacamento(self):
        area = self.dialog.get_content_area()
        self.assertEqual(area.get_border_width(), cg.UI_GAP_L)
        self.assertEqual(area.get_spacing(), dialogs.UI_GAP_M)

    def test_texto_de_apoio_acompanha_o_modo_de_entrada(self):
        self.dialog.destroy()
        self.e.keyboard_mouse_active = True
        self.dialog = self.e.build_help_dialog()
        intro = all_labels(self.dialog.get_content_area())[1].get_text()
        self.assertIn("setas ou Tab", intro)
        self.dialog.destroy()
        self.e.keyboard_mouse_active = False
        self.dialog = self.e.build_help_dialog()
        intro = all_labels(self.dialog.get_content_area())[1].get_text()
        self.assertIn("direcional ou analógico", intro)

    def test_nao_muda_de_tamanho_com_a_janela_inativa(self):
        from test_state_geometry import all_widgets, snapshot
        widgets = all_widgets(self.dialog)
        before = snapshot(widgets)
        self.dialog.set_state_flags(Gtk.StateFlags.BACKDROP, False)
        gui_support.pump(150)
        self.assertEqual([w for w, a, b in zip(widgets, before, snapshot(widgets)) if a != b], [])

    def test_show_help_abre_e_fecha(self):
        self.dialog.destroy()
        closed = []

        def close():
            for window in Gtk.Window.list_toplevels():
                if isinstance(window, Gtk.Dialog) and window.get_visible():
                    window.response(Gtk.ResponseType.CLOSE)
                    closed.append(True)
            return False
        GLib.timeout_add(400, close)
        self.e.show_help()
        self.assertTrue(closed)
        self.dialog = Gtk.Dialog()
