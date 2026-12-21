"""0.10.16 item 3: catálogo persistente de controles conhecidos (comportamental, sem GUI)."""
import json
import multiprocessing
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_TMP = tempfile.TemporaryDirectory(prefix="catalog-test-")
os.environ["HOME"] = _TMP.name

from devices import catalog as dc  # noqa: E402

PAD_A = {"id": "serial:AAA111", "name": "8BitDo Ultimate", "detail": "AAA111"}
PAD_B = {"id": "serial:BBB222", "name": "8BitDo Ultimate", "detail": "BBB222"}


def _worker(args):
    home, idx = args
    os.environ["HOME"] = home
    sys.path.insert(0, str(ROOT / "src"))
    from devices import catalog as mod
    for n in range(15):
        mod.record_devices([{"id": f"serial:P{idx}-{n}", "name": f"Pad {idx}-{n}"}], now=1000.0 + n)


class Catalog(unittest.TestCase):
    def setUp(self):
        path = dc.catalog_path()
        for suffix in ("", ".lock", ".tmp", ".corrupt"):
            Path(str(path) + suffix).unlink(missing_ok=True)

    def test_detectado_sem_autolaunch_fica_registrado(self):
        self.assertTrue(dc.record_devices([PAD_A], now=1000.0))
        known = dc.load_known_devices()
        self.assertEqual(list(known), ["serial:AAA111"])
        self.assertEqual(known["serial:AAA111"]["name"], "8BitDo Ultimate")
        self.assertTrue(known["serial:AAA111"]["first_seen"])

    def test_reconexoes_nao_duplicam_e_atualizam_last_seen(self):
        dc.record_devices([PAD_A], now=1000.0)
        first = dc.load_known_devices()["serial:AAA111"]
        self.assertFalse(dc.record_devices([PAD_A], now=1010.0), "dentro da janela de 5 min não deve regravar")
        self.assertTrue(dc.record_devices([PAD_A], now=1000.0 + dc.LAST_SEEN_REFRESH_SECONDS + 1))
        known = dc.load_known_devices()
        self.assertEqual(len(known), 1)
        self.assertEqual(known["serial:AAA111"]["first_seen"], first["first_seen"])
        self.assertNotEqual(known["serial:AAA111"]["last_seen"], first["last_seen"])

    def test_controles_do_mesmo_modelo_com_serial_diferente_sao_distintos(self):
        dc.record_devices([PAD_A, PAD_B], now=1000.0)
        self.assertEqual(set(dc.load_known_devices()), {"serial:AAA111", "serial:BBB222"})

    def test_nome_atualizado(self):
        dc.record_devices([PAD_A], now=1000.0)
        dc.record_devices([{**PAD_A, "name": "Controle renomeado"}], now=1001.0)
        self.assertEqual(dc.load_known_devices()["serial:AAA111"]["name"], "Controle renomeado")

    def test_desconectar_nao_remove_nada(self):
        dc.record_devices([PAD_A, PAD_B], now=1000.0)
        dc.record_devices([PAD_B], now=2000.0)   # A "sumiu" da varredura
        self.assertIn("serial:AAA111", dc.load_known_devices())

    def test_arquivo_corrompido_e_preservado(self):
        path = dc.catalog_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{ isto nao e json", encoding="utf-8")
        self.assertEqual(dc.load_known_devices(), {})
        dc.record_devices([PAD_A], now=1000.0)
        self.assertEqual(Path(str(path) + ".corrupt").read_text(encoding="utf-8"), "{ isto nao e json")
        self.assertIn("serial:AAA111", dc.load_known_devices())

    def test_estrutura_invalida_e_tolerada(self):
        path = dc.catalog_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"devices": {"ok": {"name": "X"}, "ruim": 5, "": {"name": "vazio"}}}), encoding="utf-8")
        self.assertEqual(list(dc.load_known_devices()), ["ok"])

    def test_permissao_0600_e_json_legivel(self):
        dc.record_devices([PAD_A], now=1000.0)
        path = dc.catalog_path()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(json.loads(path.read_text())["version"], dc.CATALOG_VERSION)

    def test_entradas_invalidas_ignoradas(self):
        self.assertFalse(dc.record_devices([{"id": ""}, {"name": "sem id"}, None, "x"]))
        self.assertFalse(dc.catalog_path().exists())

    def test_nao_toca_config_json(self):
        cfg = Path(os.environ["HOME"]) / ".config" / "fastpad" / "config.json"
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text('{"intocado": true}', encoding="utf-8")
        dc.record_devices([PAD_A], now=1000.0)
        self.assertEqual(cfg.read_text(), '{"intocado": true}')

    def test_gravacoes_concorrentes_de_processos_nao_se_perdem(self):
        ctx = multiprocessing.get_context("fork")
        with ctx.Pool(4) as pool:
            pool.map(_worker, [(os.environ["HOME"], i) for i in range(4)])
        self.assertEqual(len(dc.load_known_devices()), 4 * 15)

    def test_fingerprint_detail(self):
        self.assertEqual(dc.fingerprint_detail("serial:abc"), "abc")
        self.assertEqual(dc.fingerprint_detail("path:pci-0:usb-1"), "pci-0:usb-1")
        self.assertEqual(dc.fingerprint_detail("device:1:2:Nome"), "1:2:Nome")
