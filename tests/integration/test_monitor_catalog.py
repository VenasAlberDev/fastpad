"""0.10.16 item 3: o monitor em segundo plano registra todo controle detectado no catálogo."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_TMP = tempfile.TemporaryDirectory(prefix="monitor-catalog-test-")
os.environ["HOME"] = _TMP.name
os.environ.setdefault("XDG_RUNTIME_DIR", _TMP.name)

import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402

cl.initialize_runtime_dependencies()


class FakeDevice:
    name = "8BitDo Ultimate Wireless"

    def __init__(self, path):
        self.path = path

    def capabilities(self):
        return {ecodes.EV_KEY: [ecodes.BTN_SOUTH]}

    def close(self):
        pass


class MonitorCatalog(unittest.TestCase):
    def setUp(self):
        base = Path(_TMP.name) / ".config" / "fastpad"
        for name in ("known_devices.json", "known_devices.lock", "config.json"):
            (base / name).unlink(missing_ok=True)
        self.launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
        self.launcher.watchers = {}
        self.launcher.device_fingerprints = {}
        self.launcher.fingerprint_nodes = {}
        self.launcher.recent_devices = {}
        self.launcher.active_prompt = None
        self.launcher.watch_controller = lambda *a, **k: None   # sem thread de leitura real
        self.offered = []
        self.launcher.offer = lambda *a, **k: self.offered.append((a, k))
        self.original_input_device = cl.evdev.InputDevice
        cl.evdev.InputDevice = FakeDevice

    def tearDown(self):
        cl.evdev.InputDevice = self.original_input_device

    def test_controle_fora_da_lista_de_autolaunch_e_registrado(self):
        write_config({**sample_config(),
                        "autolaunch_devices": [{"id": "serial:OUTRO", "name": "Outro controle"}]})
        props = {"ID_SERIAL_SHORT": "5fc368d817e4", "ID_INPUT_JOYSTICK": "1"}
        self.launcher.register_gamepad("/dev/input/event7", props, initial=True)
        known = device_catalog.load_known_devices()
        self.assertIn("serial:5fc368d817e4", known)
        self.assertEqual(known["serial:5fc368d817e4"]["name"], "8BitDo Ultimate Wireless")
        self.assertEqual(self.offered, [], "controle fora da lista não deve abrir o Launcher")

    def test_sem_autolaunch_configurado_tambem_registra(self):
        write_config(sample_config())
        self.launcher.register_gamepad("/dev/input/event7", {"ID_PATH": "pci-0000:00:14.0-usb-0:2:1.0"}, initial=True)
        self.assertIn("path:pci-0000:00:14.0-usb-0:2:1.0", device_catalog.load_known_devices())

    def test_dispositivo_que_nao_e_gamepad_nao_entra(self):
        class Keyboard(FakeDevice):
            def capabilities(self):
                return {ecodes.EV_KEY: [ecodes.KEY_A]}
        cl.evdev.InputDevice = Keyboard
        write_config(sample_config())
        self.launcher.register_gamepad("/dev/input/event4", {"ID_SERIAL_SHORT": "kbd"}, initial=True)
        self.assertEqual(device_catalog.load_known_devices(), {})

    def test_falha_ao_gravar_catalogo_nao_derruba_o_monitor(self):
        write_config(sample_config())
        original = device_catalog.record_devices
        device_catalog.record_devices = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            self.launcher.register_gamepad("/dev/input/event7", {"ID_SERIAL_SHORT": "x"}, initial=True)
        finally:
            device_catalog.record_devices = original
        self.assertIn("/dev/input/event7", self.launcher.device_fingerprints)

    def test_reconexao_nao_duplica(self):
        write_config(sample_config())
        props = {"ID_SERIAL_SHORT": "abc"}
        for _ in range(3):
            self.launcher.watchers.clear()
            self.launcher.fingerprint_nodes.clear()
            self.launcher.register_gamepad("/dev/input/event7", props, initial=True)
        self.assertEqual(list(device_catalog.load_known_devices()), ["serial:abc"])
