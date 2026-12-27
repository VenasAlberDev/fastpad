"""O botão do modo mouse no Launcher: canto esquerdo, mostra o estado do serviço e pede a troca."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from sound_support import record_sounds  # noqa: E402
from system import mouse_mode  # noqa: E402
from ui.launcher import corner_button, window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
PAD = "/dev/input/event-falso"


class MouseButton(unittest.TestCase):
    def open(self, state="", device=PAD):
        if state is None:
            mouse_mode.withdraw()
        else:
            mouse_mode.publish(state)
        self.addCleanup(mouse_mode.withdraw)
        mouse_mode.take_request()
        with mock.patch.object(launcher_window.ControllerDialog, "start_gamepads", lambda dialog: None):
            dialog = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="keyboard")
            dialog.device_path = device
            dialog.show_mouse_mode_state()
            dialog.show()
        self.addCleanup(lambda: dialog.closed or dialog.close())
        gui_support.wait_shown(dialog.window)
        gui_support.pump(250)
        return dialog

    @staticmethod
    def lit(dialog):
        return dialog.mouse_button.get_style_context().has_class("on")

    def test_os_dois_cantos_se_espelham(self):
        dialog = self.open()
        for button, mirrored in ((dialog.mouse_button, dialog.bluetooth_button), (dialog.power_button, dialog.settings_button)):
            self.check_mirrored(dialog, button, mirrored)

    def check_mirrored(self, dialog, button, gear):
        header = dialog.root.get_children()[0]
        x, y = button.translate_coordinates(header, 0, 0)
        gear_x, gear_y = gear.translate_coordinates(header, 0, 0)
        self.assertEqual((button.get_allocated_width(), button.get_allocated_height()), corner_button.SIZE)
        self.assertEqual((x, y), (header.get_allocated_width() - gear_x - corner_button.SIZE[0], gear_y))

    def test_ligar_pede_neste_controle_e_fecha(self):
        dialog = self.open()
        self.assertFalse(self.lit(dialog))
        heard = record_sounds(self)
        dialog.mouse_button.clicked()
        self.assertTrue(dialog.closed)
        self.assertEqual(heard(), ["press"], "o do modo é do serviço, quando ele liga")
        self.assertEqual(mouse_mode.take_request(), PAD)

    def test_ligado_fica_azul_e_desligar_deixa_a_tela_aberta(self):
        dialog = self.open(PAD)
        glyph = dialog.mouse_button.glyph.get_style_context()
        color = glyph.get_color(glyph.get_state())
        self.assertGreater(color.blue - color.red, 0.5)
        dialog.focus_target = "mouse"
        heard = record_sounds(self)
        dialog.activate_picker_selection()
        self.assertEqual(heard(), ["press", "mouse_off"])
        self.assertFalse(dialog.closed or self.lit(dialog))
        self.assertEqual(mouse_mode.take_request(), "")

    def test_abrir_um_aplicativo_desliga_o_modo(self):
        dialog = self.open(PAD)
        dialog.current_app = dialog.apps[0]
        with mock.patch.object(launcher_window.app_actions, "launch"):
            dialog.launch()
        self.assertEqual(mouse_mode.take_request(), "")

    def test_sem_controle_ou_sem_servico_fica_desativado(self):
        for state, device in (("", None), (None, PAD)):
            dialog = self.open(state, device)
            self.assertFalse(dialog.mouse_button.get_sensitive())
            dialog.focus_target = "bluetooth"
            dialog.move_toward("left")
            self.assertEqual(dialog.focus_target, "power", "a seleção passa por cima dele")
            dialog.move_toward("right")
            self.assertEqual(dialog.focus_target, "bluetooth")
            dialog.close()

    def test_alcancavel_pela_esquerda_e_volta(self):
        dialog = self.open()
        for direction, expected in (("up", "bluetooth"), ("left", "mouse"), ("left", "power"), ("left", "power"), ("right", "mouse"),
                                    ("right", "bluetooth"), ("right", "settings"), ("left", "bluetooth"), ("left", "mouse"),
                                    ("down", "apps")):
            dialog.move_toward(direction)
            self.assertEqual(dialog.focus_target, expected)
        for direction in ("up", "left"):
            dialog.move_toward(direction)
        self.assertTrue(dialog.mouse_button.get_style_context().has_class("focused"))


if __name__ == "__main__":
    unittest.main()
