"""0.11.0: textos das opções, coluna "Abrir" (some com "qualquer controle"), atalho global do controle no Remapear."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from evdev import ecodes  # noqa: E402
import monitor_support  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [{"id": "serial:AAA", "name": "Controle A"}], "button_mapping": {}, "button_mappings": {},
}


class Base(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.pump(400)

    def tearDown(self):
        self.e.win.destroy()


class Texts(Base):
    def test_textos_pedidos(self):
        self.assertEqual(self.e.any.get_label(), "Abrir launcher com qualquer controle")
        self.assertEqual(self.e.debug.get_label(), "Ativar logs de depuração")



class AutolaunchColumn(Base):
    def test_coluna_some_com_qualquer_controle_e_volta_sem_ele(self):
        self.assertTrue(self.e.any.get_active())
        self.assertFalse(self.e.autolaunch_column.get_visible())
        self.assertEqual(self.e.device_title.get_text(), "Controles conhecidos")
        self.e.any.set_active(False)
        gui_support.pump(100)
        self.assertTrue(self.e.autolaunch_column.get_visible())
        self.assertIn("Abrir Launcher quando", self.e.device_title.get_text())
        self.e.any.set_active(True)
        self.assertFalse(self.e.autolaunch_column.get_visible())

    def test_com_a_coluna_oculta_marcar_nao_muda_nada(self):
        self.e.device_store.append([False, "Controle B", "serial:BBB", "Desconectado"])
        last = len(self.e.device_store) - 1
        self.e.toggle_autolaunch_device(last)
        self.assertFalse(self.e.device_store[last][0])
        self.e.device_view.set_cursor(Gtk.TreePath.new_from_indices([last]))
        self.e.device_view.confirm()
        self.assertFalse(self.e.device_store[last][0])

    def test_com_a_coluna_visivel_marcar_funciona(self):
        self.e.any.set_active(False)
        self.e.device_store.append([False, "Controle B", "serial:BBB", "Desconectado"])
        self.e.toggle_autolaunch_device(len(self.e.device_store) - 1)
        self.assertTrue(self.e.device_store[len(self.e.device_store) - 1][0])

    def test_selecao_salva_e_preservada_ao_ligar_qualquer_controle(self):
        self.e.any.set_active(False)
        row = [r for r in self.e.device_store if r[2] == "serial:AAA"]
        self.assertTrue(row and row[0][0], "controle salvo continua marcado")
        self.e.any.set_active(True)
        saved = self.e.collect_config()
        self.assertEqual([item["id"] for item in saved["autolaunch_devices"]], ["serial:AAA"])
        self.assertTrue(saved["any_controller"])


class FakeDevice:
    name = "8BitDo Ultimate Wireless"

    def __init__(self, path):
        self.path = path

    def capabilities(self):
        return {ecodes.EV_KEY: [ecodes.BTN_SOUTH]}

    def close(self):
        pass


class MonitorRules(unittest.TestCase):
    """Regra do monitor em segundo plano: a lista só filtra quando "qualquer controle" está desligado."""

    def setUp(self):
        base = HOME / ".config" / "fastpad"
        for name in ("known_devices.json", "known_devices.lock", "config.json"):
            (base / name).unlink(missing_ok=True)
        self.launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
        self.launcher.watchers = {}
        self.launcher.device_fingerprints = {}
        self.launcher.fingerprint_nodes = {}
        self.launcher.open_apps = monitor_support.open_apps()
        self.launcher.recent_devices = {}
        self.launcher.active_prompt = None
        self.launcher.watch_controller = lambda *a, **k: None
        self.offered = []
        self.launcher.offer = lambda *a, **k: self.offered.append((a, k))
        self.original = cl.evdev.InputDevice
        cl.evdev.InputDevice = FakeDevice

    def tearDown(self):
        cl.evdev.InputDevice = self.original

    def connect(self, any_controller, listed):
        write_config({**sample_config(), "any_controller": any_controller,
                        "autolaunch_devices": [{"id": i, "name": "X"} for i in listed]})
        self.launcher.fingerprint_nodes = {}
        self.offered.clear()
        self.launcher.register_gamepad("/dev/input/event7", {"ID_SERIAL_SHORT": "5fc368d817e4"}, initial=False)
        monitor_support.settle()

    def test_qualquer_controle_ligado_ignora_a_lista(self):
        self.connect(True, ["serial:OUTRO"])
        self.assertEqual(len(self.offered), 1, "a lista não pode bloquear com 'qualquer controle' ligado")

    def test_qualquer_controle_desligado_so_abre_os_marcados(self):
        self.connect(False, ["serial:OUTRO"])
        self.assertEqual(self.offered, [])

    def test_qualquer_controle_desligado_abre_o_marcado(self):
        self.connect(False, ["serial:5fc368d817e4"])
        self.assertEqual(len(self.offered), 1)


class AutostartRule(unittest.TestCase):
    def test_autostart_vale_para_qualquer_controle_quando_ligado(self):
        launched = []
        for any_controller, listed, expected in ((True, [], 1), (False, [], 0), (False, ["serial:ZZZ"], 1)):
            config = {**sample_config(), "any_controller": any_controller,
                      "autolaunch_devices": [{"id": i, "name": "X"} for i in listed],
                      "applications": [{"name": "A", "command": "/bin/true", "arguments": "", "autostart_on_connect": True}]}
            dialog = launcher_window.ControllerDialog(None, config, initial_input_mode="keyboard")
            dialog.show()
            gui_support.pump(200)
            dialog.device_fingerprint = "serial:ZZZ"
            dialog.launch = lambda: launched.append(1)
            before = len(launched)
            dialog.autostart_app_for_connected_device()
            gui_support.wait_app(dialog)
            self.assertEqual(len(launched) - before, expected, (any_controller, listed))
            dialog.close()


class PadShortcutRow(Base):
    def open_dialog(self):
        dialog = self.e.build_remap_dialog("gamepad")
        dialog.show_all()
        return dialog

    def test_linha_do_atalho_global_mostra_a_combinacao(self):
        dialog = self.open_dialog()
        try:
            button = self.e.remap_capture_buttons["home"]
            self.assertEqual(button.get_label(), "HOME + SELECT + START")
            names = []

            def walk(widget):
                if isinstance(widget, Gtk.Label):
                    names.append(widget.get_text())
                if isinstance(widget, Gtk.Container):
                    for child in widget.get_children():
                        walk(child)
            walk(dialog)
            self.assertIn("Atalho global (abre o Launcher)", names)
        finally:
            dialog.destroy()

    def test_combinacao_acompanha_os_botoes_remapeados_e_o_restaurar(self):
        dialog = self.open_dialog()
        try:
            self.e.pending_button_capture = "select"
            self.e._finish_button_capture("select", 312)           # SELECT passa a ser outro botão (LT)
            self.assertEqual(self.e.remap_capture_buttons["home"].get_label(), "HOME + LT + START")
            self.e.pending_button_capture = "home"
            self.e._finish_button_capture("home", 317)
            self.assertEqual(self.e.remap_capture_buttons["home"].get_label(), "L3 + LT + START")
            self.e._reset_remap_defaults()
            self.assertEqual(self.e.remap_capture_buttons["home"].get_label(), "HOME + SELECT + START")
        finally:
            dialog.destroy()

    def test_grade_de_botoes_e_acoes_mostra_a_mesma_combinacao(self):
        self.e.keyboard_mouse_active = False
        self.e.update_button_action_labels()
        self.assertEqual(self.e.button_action_key_labels["launcher_shortcut"].get_label(), "HOME + SELECT + START")


class StatusText(Base):
    def test_status_nao_repete_o_atalho_global_depois_de_capturar(self):
        dialog = self.e.build_remap_dialog("keyboard")
        dialog.show_all()
        try:
            self.e.pending_button_capture = None
            self.e.keyboard_draft = dict(self.e.keyboard_mapping)
            error = self.e.apply_global_hotkey_capture("F12", 96)
            self.assertIsNone(error)
            self.e.remap_status.set_text(self.e.REMAP_HINT)
            self.assertNotIn("Atalho global", self.e.remap_status.get_text())
        finally:
            dialog.destroy()

    def test_captura_de_botao_deixa_so_a_dica(self):
        dialog = self.e.build_remap_dialog("gamepad")
        dialog.show_all()
        try:
            self.e.pending_button_capture = "confirm"
            self.e._finish_button_capture("confirm", 307)
            self.assertEqual(self.e.remap_status.get_text(), self.e.REMAP_HINT)
        finally:
            dialog.destroy()
