"""0.10.19: o atalho global (tecla que abre o Launcher) é remapeável; o monitor usa a tecla escolhida."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_TMP = tempfile.TemporaryDirectory(prefix="hotkey-test-")
os.environ["HOME"] = _TMP.name
os.environ.setdefault("XDG_RUNTIME_DIR", _TMP.name)

from input import keyboard as km  # noqa: E402
import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()


class GlobalHotkeyCodes(unittest.TestCase):
    def test_sem_tecla_configurada_nenhuma_abre_o_launcher(self):
        """Sem código gravado não há tecla; o padrão (Nitro) é posto pela normalização, em schema.py."""
        for config in ({}, None, {"launcher_hotkey_code": 0}):
            self.assertEqual(km.global_hotkey_codes(config), set())

    def test_tecla_personalizada_substitui_a_nitro(self):
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": 88}), {88})
        self.assertNotIn(148, km.global_hotkey_codes({"launcher_hotkey_code": 88}))

    def test_lista_extra_antiga_nao_vale_mais(self):
        """Saiu do formato. Com outra tecla escolhida, ela mantinha a Nitro abrindo o Launcher."""
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": 88, "launcher_hotkey_codes": [148, 425]}), {88})

    def test_alias_antigo_acompanha_a_nitro_configurada_explicitamente(self):
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": 148}), {148, 425})
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": 425}), {148, 425})

    def test_valores_invalidos_sao_ignorados(self):
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": "abc"}), set())
        self.assertEqual(km.global_hotkey_codes({"launcher_hotkey_code": 99999}), set())

    def test_monitor_usa_a_mesma_regra(self):
        self.assertEqual(launcher_monitor.ControllerLauncher.global_key_codes({}), set())
        self.assertEqual(launcher_monitor.ControllerLauncher.global_key_codes({"launcher_hotkey_code": 148}), {148, 425})
        self.assertEqual(launcher_monitor.ControllerLauncher.global_key_codes({"launcher_hotkey_code": 88}), {88})

    def test_monitor_le_a_tecla_do_config_json_de_verdade(self):
        write_config({**sample_config(), "launcher_hotkey_code": 88, "launcher_hotkey_name": "F12",
                        })
        config = STORE.load()
        self.assertEqual(config["launcher_hotkey_code"], 88)
        self.assertEqual(config["launcher_hotkey_name"], "F12", "a chave extra precisa sobreviver ao load_config")
        self.assertEqual(launcher_monitor.ControllerLauncher.global_key_codes(config), {88})


class Labels(unittest.TestCase):
    def test_rotulo_padrao_e_nitro(self):
        self.assertEqual(km.hotkey_label(148, ""), "TECLA NITRO")
        self.assertEqual(km.hotkey_label(425, None), "TECLA NITRO")

    def test_rotulo_pelo_nome_da_tecla(self):
        self.assertEqual(km.hotkey_label(88, "F12"), "F12")
        self.assertEqual(km.hotkey_label(30, "a"), "A")

    def test_rotulo_sem_nome_usa_o_codigo(self):
        self.assertEqual(km.hotkey_label(88, ""), "TECLA 88")

    def test_codigo_evdev_a_partir_do_keycode_do_x(self):
        self.assertEqual(km.evdev_code_from_hardware_keycode(96), 88)      # F12
        self.assertEqual(km.evdev_code_from_hardware_keycode(9), 1)        # Esc
        self.assertIsNone(km.evdev_code_from_hardware_keycode(8))
        self.assertIsNone(km.evdev_code_from_hardware_keycode(0))
        self.assertIsNone(km.evdev_code_from_hardware_keycode("x"))
        self.assertIsNone(km.evdev_code_from_hardware_keycode(5000))


class Conflicts(unittest.TestCase):
    def test_tecla_global_igual_a_uma_acao_do_launcher_e_recusada(self):
        error = km.validate_global_hotkey(dict(km.DEFAULT_KEYBOARD_MAPPING), "Return")
        self.assertIn("Confirmar", error)

    def test_tecla_livre_e_aceita(self):
        self.assertIsNone(km.validate_global_hotkey(dict(km.DEFAULT_KEYBOARD_MAPPING), "F12"))

    def test_modificadora_e_recusada(self):
        self.assertIsNotNone(km.validate_global_hotkey(dict(km.DEFAULT_KEYBOARD_MAPPING), "Shift_L"))

    def test_acao_igual_a_tecla_global_e_recusada(self):
        error = km.validate_assignment(dict(km.DEFAULT_KEYBOARD_MAPPING), "edit", "F12", global_name="F12")
        self.assertIn("Atalho global", error)
        self.assertIsNone(km.validate_assignment(dict(km.DEFAULT_KEYBOARD_MAPPING), "edit", "F11", global_name="F12"))
