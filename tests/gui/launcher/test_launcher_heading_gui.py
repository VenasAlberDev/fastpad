"""Cabeçalho do Launcher, medido na tela: título no centro, engrenagem no canto direito (24 px da borda, 8 px do topo)
com o selo do botão centrado logo abaixo, e a engrenagem abre as configurações soltando o controle.

Substitui (beta.13) as asserções de texto de test_regressions_history.py, test_source_action_grid.py,
test_source_ui_revision.py e test_source_validate_inline.py sobre `settings_group` e `settings_key_hint`."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import app_editor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()

CONFIG = {**sample_config(), "confirm_before_launch": True}
CONFIG["applications"] = [
    {"name": "Um", "command": "/bin/true", "arguments": ""},
    {"name": "Dois", "command": "/bin/true", "arguments": ""},
]


def rect(widget, reference):
    """(x, y, largura, altura) de `widget` nas coordenadas de `reference`."""
    allocation = widget.get_allocation()
    x, y = widget.translate_coordinates(reference, 0, 0)
    return x, y, allocation.width, allocation.height


def header_of(dialog):
    """O cabeçalho: o Gtk.Overlay que contém a engrenagem."""
    widget = dialog.settings_button
    while widget is not None and widget.get_parent() is not dialog.root:
        widget = widget.get_parent()
    return widget


class Heading(unittest.TestCase):
    def setUp(self):
        self.dialog = launcher_window.ControllerDialog(None, dict(CONFIG), initial_input_mode="gamepad")
        self.dialog.show()
        gui_support.wait_shown(self.dialog.window)
        gui_support.pump(250)

    def tearDown(self):
        if not self.dialog.closed:
            self.dialog.close()

    def test_engrenagem_no_canto_direito_com_o_selo_centrado_embaixo(self):
        header = header_of(self.dialog)
        self.assertIsNotNone(header)
        width, height = header.get_allocated_width(), header.get_allocated_height()
        self.assertGreaterEqual(height, 112)
        gx, gy, gw, gh = rect(self.dialog.settings_button, header)
        self.assertEqual(gw, 56)
        self.assertGreaterEqual(gh, 40)      # 40 é o mínimo; o símbolo de 30 px a deixa mais alta
        self.assertEqual(width - (gx + gw), 24, "a engrenagem fica a 24 px da borda direita")
        self.assertEqual(gy, 8, "e a 8 px do topo")
        badge = self.dialog.settings_key_hint
        self.assertTrue(badge.get_visible())
        bx, by, bw, bh = rect(badge, header)
        self.assertEqual((bw, bh), (56, 26))
        self.assertEqual(by, gy + gh, "o selo fica logo abaixo da engrenagem")
        self.assertEqual(bx + bw / 2, gx + gw / 2, "centrado sob ela")

    def test_titulo_centrado_e_sem_cortar_pela_engrenagem(self):
        header = header_of(self.dialog)
        title = next(child for child in header.get_children() if child is not self.dialog.settings_button.get_parent())
        tx, _ty, tw, _th = rect(title, header)
        self.assertAlmostEqual(tx + tw / 2, header.get_allocated_width() / 2, delta=1)
        layout_width = title.get_layout().get_pixel_size()[0]
        gx = rect(self.dialog.settings_button, header)[0]
        self.assertLess(header.get_allocated_width() / 2 + layout_width / 2, gx, "o texto do título não passa sob a engrenagem")

    def test_engrenagem_abre_as_configuracoes_e_solta_o_controle(self):
        started = []
        with mock.patch.object(app_editor.instance, "start", side_effect=started.append):
            self.dialog.settings_button.clicked()
            gui_support.pump(100)
        self.assertTrue(self.dialog.closed, "o Launcher fecha antes, para soltar o controle")
        self.assertEqual(len(started), 1)
        self.assertTrue(started[0][0].endswith("fastpad-config"))
        self.assertIn("--input-mode", started[0])
        self.assertNotIn("--edit-app-index", started[0])

