"""1.0.0-beta.3: o Launcher sem nenhum aplicativo configurado avisa e leva às configurações."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config import schema  # noqa: E402

cl.initialize_runtime_dependencies()
from pad_support import make_reader  # noqa: E402
from gi.repository import Gtk  # noqa: E402


def texts(widget):
    if isinstance(widget, Gtk.Label):
        return [widget.get_text()]
    if isinstance(widget, Gtk.Container):
        return [text for child in widget.get_children() for text in texts(child)]
    return []


class LauncherVazio(unittest.TestCase):
    def open(self, config):
        dialog = launcher_window.ControllerDialog(None, config, initial_input_mode="keyboard")
        dialog.opened = []
        dialog.open_settings = lambda *_args: dialog.opened.append(True)
        dialog.show()
        gui_support.pump(400)
        self.addCleanup(lambda: (dialog.close(), gui_support.pump(200)))
        return dialog

    def test_mostra_o_aviso_e_confirmar_abre_as_configuracoes(self):
        dialog = self.open(schema.defaults())
        self.assertTrue(any("Nenhum aplicativo configurado" in text for text in texts(dialog.window)))
        for direction in (1, -1):
            dialog.move_selection(direction)
        dialog.edit_selected_app()
        dialog.close_selected_app()
        gui_support.pump(100)
        self.assertEqual(dialog.focus_target, "settings")
        dialog.activate_picker_selection()
        self.assertEqual(dialog.opened, [True])

    def test_analogico_anda_so_entre_os_botoes_do_canto(self):
        dialog = self.open(schema.defaults())
        dialog.reader, _pad = make_reader()
        dialog.axis_role = lambda code: "horizontal" if code == 0 else "vertical"
        steps = ((0, -1, "bluetooth"), (0, -1, "power"), (0, -1, "power"), (0, 1, "bluetooth"), (0, 1, "settings"), (1, 1, "settings"), (0, 1, "settings"))
        for code, direction, focus in steps:
            dialog.handle_axis_transition(code, direction)
            gui_support.pump(200)
            self.assertEqual(dialog.focus_target, focus, (code, direction))
        dialog.activate_picker_selection()
        self.assertEqual(dialog.opened, [True])

    def test_controle_conectado_abre_o_launcher_vazio(self):
        real, opened = launcher_window.ControllerDialog, []

        def dialog_without_device(_devnode, config, **options):
            opened.append(real(None, config, **options))
            return opened[-1]

        monitor = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
        monitor.active_prompt, monitor.recent_devices = None, {}
        with mock.patch.object(launcher_monitor, "ControllerDialog", dialog_without_device), \
                mock.patch.object(launcher_monitor, "is_gamepad", lambda _dev: True), \
                mock.patch.object(cl.evdev, "InputDevice", mock.Mock()):
            monitor.offer("/dev/input/event-teste", {"ID_SERIAL": "teste"}, autostart=True)
        self.assertEqual(len(opened), 1, "o Launcher vazio precisa abrir pelo controle")
        gui_support.pump(300)
        self.assertEqual(opened[0].focus_target, "settings")
        opened[0].close()
        gui_support.pump(200)

    def test_com_aplicativos_nao_ha_aviso(self):
        dialog = self.open(schema.normalize({"config_version": 11, "applications": [
            {"name": "A", "command": "/bin/true"}]}))
        self.assertFalse(any("Nenhum aplicativo" in text for text in texts(dialog.window)))
        self.assertEqual(dialog.focus_target, "apps")
