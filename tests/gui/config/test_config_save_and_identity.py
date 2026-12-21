"""0.13.0: a configuração só é gravada quando há mudança; o valor udev "noserial" não identifica um controle."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
import monitor_main as cl  # noqa: E402
from config.store import STORE  # noqa: E402
from devices import identity  # noqa: E402

CONFIG = HOME / ".config" / "fastpad" / "config.json"
OLD = 1_000_000_000        # mtime antigo: qualquer gravação o troca


def age():
    os.utime(CONFIG, (OLD, OLD))


def written():
    return CONFIG.stat().st_mtime != OLD


class GravaSoQuandoMuda(unittest.TestCase):
    """0.13.0: ler só gravava se algo mudasse. 1.0.0-beta.3: ler nunca grava; salvar só grava se algo mudou.
    Sem arquivo e corrompido: tests/gui/config/test_editor_config_store.py."""

    def setUp(self):
        CONFIG.unlink(missing_ok=True)

    def save(self):
        cg.STORE.update(lambda data: None)

    def test_segunda_gravacao_sem_mudanca_nao_regrava(self):
        self.save()
        age()
        self.save()
        self.assertFalse(written(), "nada mudou: o arquivo não pode ser regravado")

    def test_configuracao_completa_de_outra_ordem_nao_e_regravada(self):
        data = cg.STORE.load()
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(dict(reversed(list(data.items())))))
        age()
        self.save()
        self.assertFalse(written(), "só a ordem das chaves mudou")

    def test_gravacao_repetida_com_perfis_e_controles_nao_regrava(self):
        gui_support.write_config(HOME, {
            "config_version": 11, "applications": [{"name": "A", "command": "/bin/true"}],
            "autolaunch_devices": [{"id": "serial:X", "name": "Pad"}],
            "button_mappings": {"serial:X": {"confirm": 305, "back": 304}},
            "launcher_pad_combo": [310, 311], "launcher_hotkey_combo": [59, 60]})
        self.save()
        age()
        self.save()
        self.assertFalse(written())

    def test_ler_nao_grava_a_migracao_e_salvar_grava_uma_vez(self):
        gui_support.write_config(HOME, {"config_version": 8, "applications": [{"name": "A", "command": "/bin/true"}]})
        age()
        data = cg.STORE.load()
        self.assertEqual(STORE.load(), data)
        self.assertFalse(written(), "ler não grava")
        self.save()
        self.assertTrue(written())
        self.assertEqual(json.loads(CONFIG.read_text()), data)
        self.assertEqual(data["config_version"], cg.CONFIG_VERSION)
        age()
        self.save()
        self.assertFalse(written())

    def test_valor_corrigido_pela_normalizacao_e_gravado_ao_salvar(self):
        data = cg.STORE.load()
        data["launcher_pad_combo"] = [310]          # um botão só: inválido
        gui_support.write_config(HOME, data)
        self.assertEqual(STORE.load()["launcher_pad_combo"], [])
        self.save()
        self.assertEqual(json.loads(CONFIG.read_text())["launcher_pad_combo"], [])


class SemSerial(unittest.TestCase):
    def both(self, properties, name="Pad", node="/dev/input/event9"):
        device = SimpleNamespace(name=name, close=lambda: None)
        with mock.patch.object(identity.pyudev, "Devices", SimpleNamespace(
                from_device_file=lambda _context, _node: SimpleNamespace(properties=properties))), \
                mock.patch.object(identity.evdev, "InputDevice", lambda _node: device):
            a = cg.fingerprint_for_path(node)
        b = cl.controller_fingerprint(properties, name, node)
        self.assertEqual(a, b, "monitor e configurador precisam concordar")
        return a

    def test_noserial_cai_no_caminho_da_porta(self):
        fp = self.both({"ID_SERIAL_SHORT": "noserial", "ID_PATH": "pci-0000:00:14.0-usb-0:2:1.0"})
        self.assertEqual(fp, "path:pci-0000:00:14.0-usb-0:2:1.0")

    def test_noserial_no_id_serial_tambem_nao_vale(self):
        fp = self.both({"ID_SERIAL": "noserial", "ID_VENDOR_ID": "045e", "ID_MODEL_ID": "028e"}, "Xbox")
        self.assertEqual(fp, "device:045e:028e:Xbox")

    def test_maiusculas_tambem(self):
        self.assertNotIn("serial:", self.both({"ID_SERIAL_SHORT": "NoSerial", "ID_PATH": "p"}))

    def test_dois_controles_sem_serial_em_portas_diferentes_nao_se_misturam(self):
        one = self.both({"ID_SERIAL_SHORT": "noserial", "ID_PATH": "porta-1"})
        two = self.both({"ID_SERIAL_SHORT": "noserial", "ID_PATH": "porta-2"})
        self.assertNotEqual(one, two)

    def test_serial_de_verdade_continua_identico(self):
        self.assertEqual(self.both({"ID_SERIAL_SHORT": "5fc368d817e4", "ID_PATH": "p"}), "serial:5fc368d817e4")
        self.assertEqual(self.both({"ID_SERIAL": "8BitDo_Ultimate_ABC"}), "serial:8BitDo_Ultimate_ABC")
