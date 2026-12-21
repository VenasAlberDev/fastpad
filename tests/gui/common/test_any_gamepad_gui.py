"""Beta.7: com a tela aberta vale qualquer controle conectado, inclusive o que saiu e voltou."""
import os
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config  # noqa: E402
from evdev import ecodes  # noqa: E402
from pad_support import PATH, FakePad  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
A, B, X_BUTTON, START, SELECT, HOME_BUTTON = 304, 305, 307, 315, 314, 316
OTHER = "/dev/input/event-outro"
CONFIG = {
    **sample_config(), "confirm_before_launch": True, "launcher_pad_combo": [],
    "applications": [{"name": name, "command": "/bin/true", "arguments": ""} for name in ("Um", "Dois", "Três")],
    "button_mappings": {"serial:OUTRO": {"confirm": B, "back": A}},       # o outro controle troca A e B
}


class Watcher:
    """No lugar do udev: `plugged()` é o aviso de que algo mudou."""
    made = []

    def __init__(self, on_change, **_kwargs):
        self.on_change = on_change
        self.stopped = False
        Watcher.made.append(self)

    def start(self):
        return True

    def stop(self):
        self.stopped = True


class Case(unittest.TestCase):
    def setUp(self):
        Watcher.made = []
        self.open, self.connected = {}, {}
        self.actions = []

        def open_pad(path):
            if path not in self.connected:
                raise OSError(19, "No such device")
            self.open[path] = FakePad(path)
            return self.open[path]

        def scan():
            return [{"id": id_, "name": id_, "nodes": [path]} for path, id_ in self.connected.items()]
        for patcher in (mock.patch("evdev.InputDevice", open_pad),
                        mock.patch.object(devices_section, "scan_connected_gamepads", scan),
                        mock.patch("devices.identity.scan_connected_gamepads", scan),
                        mock.patch.object(devices_section, "HotplugWatcher", Watcher),
                        mock.patch("devices.hotplug.HotplugWatcher", Watcher),
                        mock.patch("devices.identity.fingerprint_for_path", lambda path: self.connected.get(path, ""))):
            patcher.start()
            self.addCleanup(patcher.stop)
        # Só aqui a varredura vale: nos outros testes ela nunca pode achar (nem capturar) um controle real.
        environ = mock.patch.dict(os.environ)
        environ.start()
        self.addCleanup(environ.stop)
        os.environ.pop("FASTPAD_NO_EVDEV_CAPTURE", None)

    def record(self, owner, name):
        setattr(owner, name, lambda *args: self.actions.append((name, *args)) and False)

    def plug(self, path, identity):
        self.connected[path] = identity
        self.notify()

    def unplug(self, path):
        pad = self.open.pop(path)
        del self.connected[path]

        def gone():
            raise OSError(19, "No such device")
        pad.read = gone
        pad.send()
        gui_support.pump(60)
        self.notify()

    def notify(self):
        for watcher in Watcher.made:
            if not watcher.stopped:
                watcher.on_change("udev")
        gui_support.pump(150)

    def after(self, step, ms=160):
        self.actions.clear()
        step()
        gui_support.pump(ms)
        return list(self.actions)


class Launcher(Case):
    def start(self, path=PATH, **connected):
        self.connected.update(connected or {PATH: "serial:UM"})
        config = {**CONFIG, "_active_device_fingerprint": "serial:UM" if path else ""}
        self.d = launcher_window.ControllerDialog(path, config, autostart=False)
        self.addCleanup(lambda: self.d.closed or self.d.close())
        self.d.show()
        gui_support.pump(300)
        self.d.on_window_focus_in()
        for name in ("activate_picker_selection", "handle_back", "move_selection", "close_by_shortcut"):
            self.record(self.d, name)

    GO, BACK = [("activate_picker_selection",)], [("handle_back",)]

    def test_controle_que_volta_no_mesmo_no(self):
        self.start()
        self.unplug(PATH)
        self.plug(PATH, "serial:UM")
        self.assertTrue(self.open[PATH].grabbed)
        self.assertEqual(self.after(lambda: self.open[PATH].press(A)), self.GO)

    def test_controle_que_volta_em_outro_no(self):
        self.start()
        self.unplug(PATH)
        self.plug(OTHER, "serial:UM")
        self.assertEqual(self.after(lambda: self.open[OTHER].press(A)), self.GO)
        self.assertEqual(self.d.device_path, OTHER, "as configurações abrem com o controle que está em uso")

    def test_controle_ligado_com_a_tela_aberta_sem_nenhum(self):
        self.start(path=None, **{})
        self.connected.clear()
        self.plug(OTHER, "serial:UM")
        self.assertEqual(self.after(lambda: self.open[OTHER].press(A)), self.GO)

    def test_segundo_controle_usa_o_proprio_mapeamento(self):
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})
        self.assertTrue(self.open[PATH].grabbed and self.open[OTHER].grabbed)
        self.assertEqual(self.after(lambda: self.open[OTHER].press(B), 300), self.GO)
        self.assertEqual(self.after(lambda: self.open[OTHER].press(A), 300), self.BACK)
        self.assertEqual(self.after(lambda: self.open[PATH].press(A), 300), self.GO)

    def test_legenda_acompanha_o_controle_em_uso(self):
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})
        self.after(lambda: self.open[PATH].press(ecodes.BTN_TL), 300)
        before = self.d.hint_label.get_text()
        self.after(lambda: self.open[OTHER].press(ecodes.BTN_TL), 300)
        self.assertNotEqual(self.d.hint_label.get_text(), before)

    def test_atalho_global_pelo_segundo_controle(self):
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})
        self.open[PATH].send((1, START, 1), (1, START, 0))
        gui_support.pump(300)

        def combo():
            self.open[OTHER].send(*((1, code, 1) for code in (START, SELECT, HOME_BUTTON)))
        self.assertIn(("close_by_shortcut",), self.after(combo, 500))

    def test_espelho_do_mesmo_controle_nao_repete_o_toque(self):
        """O Steam Input cria um controle virtual que repete o físico."""
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})

        def both():
            for path in (PATH, OTHER):
                self.open[path].send((1, A, 1))
                gui_support.pump(10)
            for path in (PATH, OTHER):
                self.open[path].send((1, A, 0))
        self.assertEqual(self.after(both), self.GO)

    def test_sem_foco_nenhum_fica_capturado_e_quem_chega_tambem_nao(self):
        self.start()
        self.d.on_window_focus_out()
        self.plug(OTHER, "serial:OUTRO")
        self.assertFalse(self.open[PATH].grabbed or self.open[OTHER].grabbed)
        self.assertEqual(self.after(lambda: self.open[OTHER].press(A)), [])
        self.d.on_window_focus_in()
        self.assertTrue(self.open[PATH].grabbed and self.open[OTHER].grabbed)

    def test_fechar_solta_todos_e_para_de_acompanhar(self):
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})
        self.d.close()
        self.assertEqual([pad.calls[-2:] for pad in self.open.values()], [["ungrab", "close"]] * 2)
        self.assertTrue(all(watcher.stopped for watcher in Watcher.made))


class Config(Case):
    def setUp(self):
        super().setUp()
        gui_support.write_config(HOME, CONFIG)

    def start(self, path=PATH, **connected):
        self.connected.update(connected)
        with mock.patch.object(cg, "find_gamepad", lambda _path=None: path), \
                mock.patch.object(cg, "fingerprint_for_path", lambda node: self.connected.get(node, "")):
            self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        self.e.any_window_active = lambda: True
        self.record(self.e, "dispatch_navigation")
        self.e.on_application_focus_in()
        gui_support.pump(250)

    GO, BACK = [("dispatch_navigation", "activate")], [("dispatch_navigation", "back")]

    def test_controle_que_volta(self):
        self.start(**{PATH: "serial:UM"})
        self.unplug(PATH)
        self.assertIn("interrompida", self.e.status.get_text())
        self.plug(OTHER, "serial:UM")
        self.assertNotIn("interrompida", self.e.status.get_text())
        self.assertEqual(self.after(lambda: self.open[OTHER].press(A)), self.GO)
        self.assertEqual(self.e.nav_path, OTHER)

    def test_controle_ligado_com_a_tela_aberta_sem_nenhum(self):
        self.start(path=None)
        self.plug(OTHER, "serial:OUTRO")
        self.assertEqual(self.after(lambda: self.open[OTHER].press(B)), self.GO)
        self.assertEqual(self.e.device_fingerprint, "serial:OUTRO")

    def test_cada_controle_com_o_seu_mapeamento(self):
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})
        self.assertEqual(self.after(lambda: self.open[PATH].press(A), 300), self.GO)
        self.assertEqual(self.after(lambda: self.open[OTHER].press(A), 300), self.BACK)

    def test_trocar_de_controle_nao_mistura_os_mapeamentos_gravados(self):
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})
        self.after(lambda: self.open[OTHER].press(A), 300)
        data = self.e.collect_config()
        self.assertEqual(data["button_mapping"]["confirm"], A)
        self.assertEqual(data["button_mappings"]["serial:OUTRO"]["confirm"], B)
        self.assertNotIn("serial:UM", data["button_mappings"])

    def test_com_o_remapear_aberto_o_perfil_em_edicao_nao_muda(self):
        self.start(**{PATH: "serial:UM", OTHER: "serial:OUTRO"})
        self.e.hide_pointer_from_controller()
        dialog = self.e.prepare_remap_dialog()
        self.addCleanup(dialog.destroy)
        self.assertEqual(self.after(lambda: self.open[OTHER].press(A), 300), self.BACK, "navega com o próprio mapa")
        self.assertEqual(self.e.device_fingerprint, "serial:UM")
        self.e.pending_button_capture = "confirm"
        self.record(self.e, "_finish_button_capture")
        self.assertEqual(self.after(lambda: self.open[OTHER].press(X_BUTTON), 300), [],
                         "o botão de outro controle não entra no perfil deste")
        self.assertEqual(self.after(lambda: self.open[PATH].press(X_BUTTON), 300),
                         [("_finish_button_capture", "confirm", X_BUTTON)])
        self.e.pending_button_capture = None
