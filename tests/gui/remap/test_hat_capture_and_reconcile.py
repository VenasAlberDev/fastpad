"""0.12.0 (GUI): D-pad por eixo (hat) na captura do Remapear e reconciliação lenta da lista de controles."""
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from devices.identity import ecodes  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402
from pad_support import translate  # noqa: E402

cg.find_gamepad = lambda path=None: None
CONNECTED = []
devices_section.scan_connected_gamepads = lambda: [dict(item) for item in CONNECTED]
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
UP, DOWN, LEFT, RIGHT, X = 544, 545, 546, 547, 307
PAD = {"id": "serial:PAD1", "name": "Controle Um", "detail": "PAD1", "nodes": ["/dev/input/event90"]}


class Base(unittest.TestCase):
    def setUp(self):
        CONNECTED.clear()
        (HOME / ".config" / "fastpad" / "known_devices.json").unlink(missing_ok=True)
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.pump(500)

    def tearDown(self):
        self.e.win.destroy()


class HatNaCaptura(Base):
    def setUp(self):
        super().setUp()
        self.dialog = self.e.build_remap_dialog("gamepad")
        self.dialog.show_all()
        gui_support.pump(300)

    def tearDown(self):
        self.dialog.destroy()
        super().tearDown()

    def hat(self, axis, value):
        for item in translate((ecodes.EV_ABS, axis, value)):
            self.e.handle_controller_event(item)

    def capture(self, function_key, *events):
        seen = {"open_after": None, "progress": ""}
        queue = list(events)

        def step():
            if self.e.capture_dialog is None:
                return False
            if queue:
                self.hat(*queue.pop(0))
                # O evento é tratado num idle, que a máquina ocupada atrasa: só depois dele vale seguir.
                GLib.idle_add(lambda: GLib.timeout_add(60, step) and False)
                return False
            seen["open_after"] = True
            seen["progress"] = self.e.capture_progress.get_text()
            self.e.capture_dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(60, step)
        self.e._begin_button_capture(function_key)
        gui_support.pump(100)
        return seen

    def test_direcao_do_eixo_vira_o_botao_do_direcional(self):
        self.e.remap_draft["dpad_up"] = X
        seen = self.capture("dpad_up", (ecodes.ABS_HAT0Y, -1))
        self.assertIsNone(seen["open_after"], "a captura fecha ao mover o direcional")
        self.assertEqual(self.e.remap_draft["dpad_up"], UP)
        self.assertEqual(self.e.remap_capture_buttons["dpad_up"].get_label(), "↑")

    def test_as_quatro_direcoes(self):
        for key, axis, value, code in (("dpad_up", ecodes.ABS_HAT0Y, -1, UP),
                                       ("dpad_down", ecodes.ABS_HAT0Y, 1, DOWN),
                                       ("dpad_left", ecodes.ABS_HAT0X, -1, LEFT),
                                       ("dpad_right", ecodes.ABS_HAT0X, 1, RIGHT)):
            self.e.remap_draft[key] = X
            self.capture(key, (axis, value))
            self.assertEqual(self.e.remap_draft[key], code, key)

    def test_funcao_que_nao_e_direcional_explica_e_continua_esperando(self):
        seen = self.capture("confirm", (ecodes.ABS_HAT0Y, -1))
        self.assertTrue(seen["open_after"])
        self.assertIn("direcional", seen["progress"])
        self.assertEqual(self.e.remap_draft["confirm"], 304)

    def test_soltar_o_eixo_nao_captura_nada(self):
        seen = self.capture("dpad_up", (ecodes.ABS_HAT0Y, 0))
        self.assertTrue(seen["open_after"])

    def test_capturando_o_eixo_nao_navega_a_tela(self):
        moves = []
        self.e.dispatch_navigation = lambda *a: moves.append(a) and False
        self.capture("dpad_left", (ecodes.ABS_HAT0X, -1))
        gui_support.pump(100)
        self.assertEqual(moves, [])

    def test_fora_da_captura_o_eixo_continua_navegando(self):
        moves = []
        self.e.dispatch_navigation = lambda *a: moves.append(a) and False
        self.hat(ecodes.ABS_HAT0Y, 1)
        gui_support.pump(100)
        self.assertEqual(moves, [("move", "down")])


class Reconciliacao(Base):
    def states(self):
        return {row[2]: row[3] for row in self.e.device_store if row[2]}

    def test_controle_que_apareceu_sem_evento_entra_na_lista(self):
        self.assertEqual(self.states(), {})
        CONNECTED.append(PAD)                       # nenhum evento udev chegou
        self.e.reconcile_device_list()
        gui_support.pump_until(lambda: self.states().get("serial:PAD1") == "Conectado", 3000)
        self.assertEqual(self.states(), {"serial:PAD1": "Conectado"})

    def test_controle_que_sumiu_sem_evento_vira_desconectado(self):
        CONNECTED.append(PAD)
        self.e.refresh_device_list()
        gui_support.pump_until(lambda: self.states().get("serial:PAD1") == "Conectado", 3000)
        CONNECTED.clear()
        self.e.reconcile_device_list()
        gui_support.pump_until(lambda: self.states().get("serial:PAD1") == "Desconectado", 3000)
        self.assertEqual(self.states(), {"serial:PAD1": "Desconectado"})

    def test_sem_divergencia_a_tabela_nao_e_reconstruida(self):
        CONNECTED.append(PAD)
        self.e.refresh_device_list()
        gui_support.pump_until(lambda: self.states().get("serial:PAD1") == "Conectado", 3000)
        gui_support.pump(300)
        rebuilds = []
        original = self.e._rebuild_device_table
        self.e._rebuild_device_table = lambda connected: (rebuilds.append(1), original(connected))
        self.e.reconcile_device_list()
        gui_support.pump(600)
        self.assertEqual(rebuilds, [], "nada mudou: não mexer na tela")

    def test_com_o_monitor_udev_ativo_a_reconciliacao_e_de_um_minuto(self):
        calls = []
        saved = cg.GLib.timeout_add_seconds
        watcher = devices_section.HotplugWatcher
        devices_section.HotplugWatcher = lambda **_kw: types.SimpleNamespace(start=lambda: True, stop=lambda: None)
        cg.GLib.timeout_add_seconds = lambda seconds, func, *a: calls.append((seconds, func.__name__)) or saved(3600, lambda: False)
        try:
            self.e.start_device_hotplug()
        finally:
            cg.GLib.timeout_add_seconds, devices_section.HotplugWatcher = saved, watcher
        self.assertIn((60, "reconcile_device_list"), calls)
        self.assertNotIn((3, "refresh_device_list"), calls)
