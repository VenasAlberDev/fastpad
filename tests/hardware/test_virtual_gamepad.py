"""Gamepad virtual de verdade (uinput): a lista de controles do configurador reage ao udev real.

Saiu de tests/gui/config/test_device_list.py (na beta.11) para a pasta de hardware: só roda com
GAMEPAD_TEST_UINPUT=1, porque o dispositivo virtual é visto por todo o sistema.
"""
import os
import time
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from devices import identity  # noqa: E402

cg.find_gamepad = lambda path=None: None
REAL_SCAN = devices_section.scan_connected_gamepads   # varredura verdadeira (os testes lógicos a substituem)

BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def rows(editor):
    return [tuple(r) for r in editor.device_store]


@unittest.skipUnless(os.environ.get("GAMEPAD_TEST_UINPUT") == "1",
                     "opt-in: GAMEPAD_TEST_UINPUT=1 (o gamepad virtual é visto pelo monitor REAL instalado "
                     "e ficaria registrado no catálogo do usuário)")
@unittest.skipUnless(os.access("/dev/uinput", os.W_OK) and identity.pyudev is not None and identity.evdev is not None,
                     "uinput/pyudev/evdev indisponíveis")
class RealVirtualGamepad(unittest.TestCase):
    """Cria um gamepad virtual de verdade (uinput) e observa a GUI reagir via udev real.

    Só roda com GAMEPAD_TEST_UINPUT=1: o dispositivo virtual aparece para TODO o sistema, inclusive o
    monitor instalado, que o grava no known_devices.json real do usuário (já aconteceu na 0.10.16).
    Se rodar, remova a entrada "TESTPAD-0.10.16" do catálogo depois.
    """

    def test_conectar_e_desconectar_gamepad_virtual(self):
        import evdev
        from evdev import AbsInfo, UInput, ecodes as e
        gui_support.write_config(HOME, BASE)
        devices_section.scan_connected_gamepads = REAL_SCAN
        editor = cg.Editor()
        try:
            gui_support.pump_until(lambda: not editor.device_scan_pending, 3000)
            if not editor.hotplug_active:
                self.skipTest("monitor udev não iniciou")
            self.assertFalse(any("TESTPAD-0.10.16" in r[1] for r in rows(editor)))
            axis = AbsInfo(0, -32768, 32767, 16, 128, 0)
            caps = {
                e.EV_KEY: [e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_SELECT, e.BTN_START, e.BTN_MODE],
                e.EV_ABS: [(e.ABS_X, axis), (e.ABS_Y, axis), (e.ABS_RX, axis), (e.ABS_RY, axis)],
            }
            started = time.monotonic()
            ui = UInput(caps, name="TESTPAD-0.10.16", vendor=0x1234, product=0x5678)
            try:
                ok = gui_support.pump_until(
                    lambda: any("TESTPAD-0.10.16" in r[1] and r[3] == "Conectado" for r in rows(editor)), 4000)
                latency = time.monotonic() - started
                print(f"\n[uinput] conexão detectada em {latency:.2f}s (ok={ok})")
                self.assertTrue(ok, "gamepad virtual não apareceu como Conectado")
                self.assertLess(latency, 2.5)
            finally:
                ui.close()
            started = time.monotonic()
            ok = gui_support.pump_until(
                lambda: any("TESTPAD-0.10.16" in r[1] and r[3] == "Desconectado" for r in rows(editor)), 4000)
            print(f"[uinput] desconexão detectada em {time.monotonic() - started:.2f}s (ok={ok})")
            self.assertTrue(ok, "gamepad virtual deveria ficar como Desconectado (registro mantido)")
            self.assertEqual(sum("TESTPAD-0.10.16" in r[1] for r in rows(editor)), 1)
        finally:
            editor.win.destroy()
