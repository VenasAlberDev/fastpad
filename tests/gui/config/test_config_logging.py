"""0.10.17: o configurador deve respeitar `debug_logging` (antes: NameError em load_config() mascarado)."""
import json
import logging
import unittest

import gui_support

HOME = gui_support.bootstrap()

import config_main as cg  # noqa: E402

CONFIG = HOME / ".config" / "fastpad" / "config.json"


class ConfigLogging(unittest.TestCase):
    def setUp(self):
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        self.root = logging.getLogger()
        self.saved = (self.root.level, list(self.root.handlers))

    def tearDown(self):
        for handler in list(self.root.handlers):
            if handler not in self.saved[1]:
                self.root.removeHandler(handler)
                handler.close()
        self.root.setLevel(self.saved[0])

    def test_respeita_debug_logging_true(self):
        CONFIG.write_text(json.dumps({"config_version": 11, "debug_logging": True, "applications": []}), encoding="utf-8")
        self.assertTrue(cg.configure_logging(force_debug=False))
        self.assertEqual(self.root.level, logging.DEBUG)

    def test_respeita_debug_logging_false(self):
        CONFIG.write_text(json.dumps({"config_version": 11, "debug_logging": False, "applications": []}), encoding="utf-8")
        self.assertFalse(cg.configure_logging(force_debug=False))
        self.assertEqual(self.root.level, logging.INFO)

    def test_flag_debug_forca_debug(self):
        CONFIG.write_text(json.dumps({"config_version": 11, "debug_logging": False, "applications": []}), encoding="utf-8")
        self.assertTrue(cg.configure_logging(force_debug=True))

    def test_sem_config_ou_corrompida_usa_o_padrao_do_projeto(self):
        CONFIG.unlink(missing_ok=True)      # 1.0.0-beta.3: o padrão passou a ser o log normal
        self.assertFalse(cg.configure_logging(force_debug=False))
        CONFIG.write_text("{ nao e json", encoding="utf-8")
        self.assertFalse(cg.configure_logging(force_debug=False))

    def test_leitura_do_nivel_nao_grava_nada(self):
        CONFIG.write_text(json.dumps({"config_version": 11, "debug_logging": False, "applications": []}), encoding="utf-8")
        before = CONFIG.read_text(encoding="utf-8")
        cg.configure_logging(force_debug=False)
        self.assertEqual(CONFIG.read_text(encoding="utf-8"), before)

    def test_linha_de_inicio_registra_a_versao(self):
        # 1.0.0-beta.2: a linha de início do log do configurador traz a versão, como a do monitor.
        from app_info import APP_VERSION
        CONFIG.write_text(json.dumps({"config_version": 11, "debug_logging": False, "applications": []}), encoding="utf-8")
        log_file = cg.LOG_DIR / "fastpad-config.log"
        log_file.unlink(missing_ok=True)
        cg.configure_logging(force_debug=False)
        for handler in self.root.handlers:
            handler.flush()
        text = log_file.read_text(encoding="utf-8")
        self.assertIn(f"Settings window {APP_VERSION} started; level=INFO", text)
        for line in text.splitlines():
            self.assertRegex(line, r"mono_ms=\d+\.\d{3} ")
