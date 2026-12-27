"""0.10.20: atalho global com COMBINAÇÃO (modificadoras + tecla): lógica pura e o laço real do monitor."""
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import pytest

pytestmark = pytest.mark.slow   # laço real do monitor, com esperas

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_TMP = tempfile.TemporaryDirectory(prefix="combo-test-")
os.environ["HOME"] = _TMP.name
os.environ.setdefault("XDG_RUNTIME_DIR", _TMP.name)

from input import keyboard as km  # noqa: E402
import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from config.store import STORE  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()
CTRL_L, CTRL_R, ALT_L, SHIFT_L, META_L, KEY_L, KEY_A = 29, 97, 56, 42, 125, 38, 30


class PermissaoQueChegaDepois(unittest.TestCase):
    def test_teclado_e_aberto_quando_a_permissao_muda(self):
        """"Preparar o sistema" dá a permissão com o monitor já aberto: o udev avisa com "change", não com "add"."""
        monitor = types.SimpleNamespace(register_global_key_device="teclado", register_gamepad="controle")
        for action, expected in (("change", ["teclado"]), ("add", ["teclado", "controle"]), ("bind", [])):
            device = types.SimpleNamespace(device_node="/dev/input/event7", subsystem="input", action=action,
                                           properties={"ID_INPUT_JOYSTICK": "1"})
            with mock.patch.object(launcher_monitor.GLib, "idle_add") as idle_add:
                launcher_monitor.ControllerLauncher._process_udev_event(monitor, device)
            self.assertEqual([call.args[0] for call in idle_add.call_args_list], expected, action)


class ComboLogic(unittest.TestCase):
    def test_normaliza_codigos_validos_sem_repeticao(self):
        self.assertEqual(km.normalize_combo([29, "56", 38, 29, "x", -1, 99999]), [29, 56, 38])
        self.assertEqual(km.normalize_combo(None), [])
        self.assertEqual(km.normalize_combo("29"), [])

    def test_captura_ordena_as_modificadoras_e_poe_a_tecla_no_fim(self):
        self.assertEqual(km.combo_from_capture(KEY_L, ctrl=True, alt=True), [CTRL_L, ALT_L, KEY_L])
        self.assertEqual(km.combo_from_capture(KEY_L, meta=True, shift=True, ctrl=True), [CTRL_L, SHIFT_L, META_L, KEY_L])
        self.assertEqual(km.combo_from_capture(KEY_L), [KEY_L])

    def test_modificadora_como_tecla_principal_nao_vira_combinacao(self):
        self.assertEqual(km.combo_from_capture(CTRL_L, ctrl=True), [CTRL_L])
        self.assertIsNotNone(km.validate_combo([CTRL_L, ALT_L]))
        self.assertIsNotNone(km.validate_combo([KEY_L]), "uma tecla sozinha não é uma combinação")
        self.assertIsNone(km.validate_combo([CTRL_L, ALT_L, KEY_L]))

    def test_rotulo(self):
        self.assertEqual(km.hotkey_label(KEY_L, "l", None, [CTRL_L, ALT_L, KEY_L]), "CTRL + ALT + L")
        self.assertEqual(km.hotkey_label(KEY_L, "", ecodes, [SHIFT_L, KEY_L]), "SHIFT + L")   # sem nome GDK: usa o nome evdev
        self.assertEqual(km.hotkey_label(88, "F12", None, []), "F12")
        self.assertEqual(km.hotkey_label(148, "", None, None), "TECLA NITRO")

    def test_casamento_aceita_o_lado_direito_da_modificadora(self):
        combo = [CTRL_L, ALT_L, KEY_L]
        self.assertTrue(km.combo_matches(combo, {CTRL_L, ALT_L, KEY_L}))
        self.assertTrue(km.combo_matches(combo, {CTRL_R, ALT_L, KEY_L}), "Ctrl direito vale o mesmo")
        self.assertFalse(km.combo_matches(combo, {CTRL_L, KEY_L}), "falta a Alt")
        self.assertFalse(km.combo_matches(combo, {CTRL_L, ALT_L}), "falta a tecla principal")
        self.assertFalse(km.combo_matches([], {CTRL_L}))

    def test_dispara_so_quando_a_tecla_recem_pressionada_completa_o_conjunto(self):
        combo = [CTRL_L, ALT_L, KEY_L]
        self.assertTrue(km.combo_triggered(combo, {CTRL_L, ALT_L, KEY_L}, KEY_L))
        self.assertTrue(km.combo_triggered(combo, {CTRL_L, ALT_L, KEY_L}, ALT_L), "modificadora por último também vale")
        self.assertFalse(km.combo_triggered(combo, {CTRL_L, ALT_L, KEY_L, KEY_A}, KEY_A),
                         "outra tecla com a combinação segurada não pode disparar de novo")
        self.assertFalse(km.combo_triggered(combo, {CTRL_L, KEY_L}, KEY_L))

    def test_com_combinacao_a_tecla_principal_sozinha_nao_abre(self):
        config = {"launcher_hotkey_code": KEY_L,
                  "launcher_hotkey_combo": [CTRL_L, ALT_L, KEY_L]}
        self.assertEqual(km.global_hotkey_codes(config), set())
        self.assertNotIn(KEY_L, launcher_monitor.ControllerLauncher.global_key_codes(config))

    def test_combinacao_invalida_ou_de_uma_tecla_nao_muda_as_teclas_unicas(self):
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": 88, "launcher_hotkey_combo": [88]}), {88})
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": 148, "launcher_hotkey_combo": [CTRL_L, ALT_L]}), {148, 425})

    def test_load_config_do_monitor_preserva_e_normaliza_a_combinacao(self):
        write_config({**sample_config(), "launcher_hotkey_code": KEY_L, "launcher_hotkey_name": "l",
                        "launcher_hotkey_combo": [CTRL_L, "56", KEY_L, KEY_L]})
        self.assertEqual(STORE.load()["launcher_hotkey_combo"], [CTRL_L, ALT_L, KEY_L])


class FakeDevice:
    """Teclado falso: `fd` é uma ponta de pipe de verdade (select funciona); `read()` devolve a fila."""
    def __init__(self):
        self.queue, (self.fd, self._w) = [], os.pipe()
        self.name = "teclado-falso"

    def push(self, event):
        self.queue.append(event)
        os.write(self._w, b"x")

    def read(self):
        os.read(self.fd, 4096)
        events, self.queue[:] = list(self.queue), []
        return events

    def close(self):
        pass


class MonitorLoop(unittest.TestCase):
    """O laço REAL `watch_global_key` com um teclado falso: prova quando o Launcher é (ou não) aberto.

    Um número na sequência é uma pausa em segundos (o monitor ignora disparos a menos de 0,8 s do anterior)."""

    def run_events(self, config, sequence):
        write_config({**sample_config(), **config})
        device = FakeDevice()
        opened = []
        original_device, original_idle = cl.evdev.InputDevice, cl.GLib.idle_add
        cl.evdev.InputDevice = lambda _node: device
        cl.GLib.idle_add = lambda func, *args: opened.append(args)
        stop = threading.Event()
        launcher = object.__new__(launcher_monitor.ControllerLauncher)
        thread = threading.Thread(target=launcher.watch_global_key, args=("/dev/null-fake", stop), daemon=True)
        try:
            thread.start()
            time.sleep(0.1)
            for item in sequence:
                if isinstance(item, float):
                    time.sleep(item)
                else:
                    code, value = item
                    device.push(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))
                    time.sleep(0.03)
            time.sleep(0.4)
        finally:
            stop.set()
            thread.join(2)
            cl.evdev.InputDevice, cl.GLib.idle_add = original_device, original_idle
        return opened

    COMBO = {"launcher_hotkey_code": KEY_L, "launcher_hotkey_name": "l",
             "launcher_hotkey_combo": [CTRL_L, ALT_L, KEY_L]}

    def test_combinacao_completa_abre_o_launcher(self):
        opened = self.run_events(self.COMBO, [(CTRL_L, 1), (ALT_L, 1), (KEY_L, 1), (KEY_L, 0), (ALT_L, 0), (CTRL_L, 0)])
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0][1], KEY_L)

    def test_tecla_principal_sozinha_nao_abre(self):
        self.assertEqual(self.run_events(self.COMBO, [(KEY_L, 1), (KEY_L, 0)]), [])

    def test_combinacao_incompleta_nao_abre(self):
        self.assertEqual(self.run_events(self.COMBO, [(CTRL_L, 1), (KEY_L, 1), (KEY_L, 0), (CTRL_L, 0)]), [])

    def test_ctrl_direito_tambem_serve(self):
        self.assertEqual(len(self.run_events(self.COMBO, [(CTRL_R, 1), (ALT_L, 1), (KEY_L, 1)])), 1)

    def test_a_nitro_antiga_nao_abre_quando_ha_combinacao(self):
        self.assertEqual(self.run_events(self.COMBO, [(148, 1), (148, 0)]), [])

    def test_tecla_unica_continua_funcionando(self):
        single = {"launcher_hotkey_code": 88, "launcher_hotkey_name": "F12",
                  "launcher_hotkey_combo": []}
        self.assertEqual(len(self.run_events(single, [(88, 1), (88, 0)])), 1)

    def test_soltar_e_apertar_outra_tecla_com_a_combinacao_segurada_nao_repete(self):
        # 1,0 s depois do disparo (fora do debounce de 0,8 s) outra tecla é pressionada com a combinação segurada
        opened = self.run_events(self.COMBO, [(CTRL_L, 1), (ALT_L, 1), (KEY_L, 1), 1.0, (KEY_A, 1), (KEY_A, 0)])
        self.assertEqual(len(opened), 1)
