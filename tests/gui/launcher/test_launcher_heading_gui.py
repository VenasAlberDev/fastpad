"""Cabeçalho do Launcher, medido na tela: título no centro, engrenagem no canto direito (24 px da borda, 8 px do topo) e
o botão do Bluetooth, com o mesmo contorno, logo abaixo; a engrenagem abre as configurações soltando o controle.

Substitui (beta.13) as asserções de texto de test_regressions_history.py, test_source_action_grid.py,
test_source_ui_revision.py e test_source_validate_inline.py sobre `settings_group`."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import app_editor  # noqa: E402
from ui.launcher import corner_button  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config import schema  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()

CONFIG = {**sample_config(), "confirm_before_launch": True}
CONFIG["applications"] = [
    {"name": "Um", "command": "/bin/true", "arguments": ""},
    {"name": "Dois", "command": "/bin/true", "arguments": ""},
]
CONFIG = schema.normalize(CONFIG)      # como o programa a lê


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

    def test_engrenagem_no_canto_direito(self):
        header = header_of(self.dialog)
        self.assertIsNotNone(header)
        width, height = header.get_allocated_width(), header.get_allocated_height()
        self.assertGreaterEqual(height, 112)
        gx, gy, gw, gh = rect(self.dialog.settings_button, header)
        self.assertEqual((gw, gh), corner_button.SIZE, "o símbolo não estica o botão")
        self.assertEqual(width - (gx + gw), 24, "a engrenagem fica a 24 px da borda direita")
        self.assertEqual(gy, 8, "e a 8 px do topo")

    def test_bluetooth_abaixo_da_engrenagem_com_a_cor_do_estado(self):
        header, button = header_of(self.dialog), self.dialog.bluetooth_button
        x, y, width, height = rect(button, header)
        gx, gy, gw, gh = rect(self.dialog.settings_button, header)
        self.assertEqual(x + width / 2, gx + gw / 2, "centrado sob a engrenagem")
        self.assertGreaterEqual(y, gy + gh)
        self.assertEqual((width, height), (gw, gh), "o contorno é o mesmo, qualquer que seja o símbolo")
        for name in ("border-top-width", "border-radius"):
            values = {style.get_property(name, style.get_state()) for style in
                      (button.get_style_context(), self.dialog.settings_button.get_style_context())}
            self.assertEqual(len(values), 1, name)
        self.assertLessEqual(y + height, header.get_allocated_height(), "não é cortado pelo cabeçalho")
        colors = {}
        for powered in (True, False):
            self.dialog.apply_bluetooth_state(powered)
            glyph = button.glyph.get_style_context()
            symbol = glyph.get_color(glyph.get_state())
            colors[powered] = symbol.blue - symbol.red
        self.assertGreater(colors[True], 0.5, "símbolo azul")
        self.assertLess(colors[False], 0.15, "símbolo cinza")

    def test_contorno_so_aparece_no_botao_selecionado(self):
        def border(button):
            style = button.get_style_context()
            return style.get_property("border-top-color", style.get_state())

        buttons = {"settings": self.dialog.settings_button, "bluetooth": self.dialog.bluetooth_button}
        for powered in (True, False):
            self.dialog.apply_bluetooth_state(powered)
            seen = []
            for target in ("apps", "settings", "bluetooth"):
                self.dialog.focus_target = target
                self.dialog.update_picker_selection()
                for name, button in buttons.items():
                    self.assertTrue(gui_support.pump_until(
                        lambda: border(button).alpha == float(name == target), 1000), (powered, target, name))
                if target != "apps":
                    seen.append(border(buttons[target]).to_string())
            self.assertEqual(seen[0], seen[1], "o mesmo contorno nos dois")

    def test_bluetooth_abre_por_cima_e_o_launcher_volta_ao_fechar(self):
        gui_support.write_config(HOME, CONFIG)      # relida ao voltar
        process = mock.Mock(returncode=None, **{"poll.return_value": None})
        self.dialog.focus_target = "bluetooth"
        with mock.patch.object(app_editor.instance, "start", return_value=process) as start:
            self.dialog.activate_picker_selection()
            self.dialog.activate_picker_selection()
        start.assert_called_once()
        self.assertIn("--bluetooth", start.call_args.args[0])
        self.assertFalse(self.dialog.closed)
        self.assertTrue(self.dialog.app_editor_active, "o Launcher ignora o controle enquanto a janela está aberta")
        process.returncode, process.poll.return_value = 0, 0
        self.assertTrue(gui_support.pump_until(lambda: not self.dialog.app_editor_active, 2000))
        self.assertFalse(self.dialog.closed)
        self.assertEqual(self.dialog.focus_target, "bluetooth")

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

