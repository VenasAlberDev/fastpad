"""0.12.0 (GUI): a linha "Atalho global" do Remapear capta uma combinação de botões (segure e solte)."""
import json
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from devices.identity import ecodes  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = HOME / ".config" / "fastpad" / "config.json"
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
A, B, X, LB, RB, HOME_BTN, SELECT, START = 304, 305, 307, 310, 311, 316, 314, 315


class Base(unittest.TestCase):
    config = BASE

    def setUp(self):
        gui_support.write_config(HOME, self.config)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.pump(400)
        self.dialog = self.e.build_remap_dialog("gamepad")
        self.dialog.show_all()
        gui_support.pump(300)

    def tearDown(self):
        self.dialog.destroy()
        self.e.win.destroy()

    def row(self):
        return self.e.remap_capture_buttons["home"].get_label()

    def send(self, code, value):
        self.e.handle_controller_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))

    def capture(self, function_key, *events):
        """Abre a captura e injeta (código, valor) do controle; devolve o que se viu antes de fechar."""
        seen = {"progress": [], "open_after": None}
        queue = list(events)

        def step():
            if self.e.capture_dialog is None:
                return False
            if queue:
                self.send(*queue.pop(0))
                return True
            seen["open_after"] = True
            seen["progress"].append(self.e.capture_progress.get_text())
            self.e.capture_dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(60, step)
        self.e._begin_button_capture(function_key)
        gui_support.pump(100)
        return seen


class CombinacaoLivre(Base):
    def test_comeca_mostrando_o_padrao(self):
        self.assertEqual(self.row(), "HOME + SELECT + START")

    def test_segurar_dois_botoes_e_soltar_vira_a_combinacao(self):
        seen = self.capture("home", (LB, 1), (RB, 1), (RB, 0), (LB, 0))
        self.assertIsNone(seen["open_after"], "a captura fecha sozinha ao soltar")
        self.assertEqual(self.e.pad_combo_draft, [LB, RB])
        self.assertEqual(self.row(), "LB + RB")

    def test_o_b_dentro_da_combinacao_nao_cancela(self):
        self.capture("home", (B, 1), (RB, 1), (B, 0))
        self.assertEqual(self.e.pad_combo_draft, [B, RB])

    def test_um_botao_so_define_o_home_do_atalho_padrao(self):
        self.e.pad_combo_draft = [LB, RB]
        self.capture("home", (A, 1), (A, 0))
        self.assertEqual(self.e.pad_combo_draft, [])
        self.assertEqual(self.e.remap_draft["home"], A)
        self.assertEqual(self.row(), "A + SELECT + START")

    def test_mais_de_quatro_botoes_mostra_o_motivo_e_continua(self):
        seen = self.capture("home", (A, 1), (B, 1), (X, 1), (LB, 1), (RB, 1), (RB, 0))
        self.assertTrue(seen["open_after"])
        self.assertIn("no máximo 4", seen["progress"][0])
        self.assertEqual(self.e.pad_combo_draft, [])

    def test_mostra_o_que_ja_esta_segurado(self):
        seen = self.capture("home", (LB, 1), (RB, 1))
        self.assertTrue(seen["progress"][0].startswith("LB + RB + …"), seen)

    def test_soltar_algo_segurado_antes_da_captura_nao_conta(self):
        seen = self.capture("home", (A, 0))
        self.assertTrue(seen["open_after"])
        self.assertEqual(self.e.pad_combo_draft, [])

    def test_outras_funcoes_continuam_captando_no_aperto(self):
        self.capture("confirm", (X, 1))
        self.assertEqual(self.e.remap_draft["confirm"], X)

    def test_restaurar_padroes_apaga_a_combinacao(self):
        self.capture("home", (LB, 1), (RB, 1), (RB, 0))
        self.e._reset_remap_defaults()
        self.assertEqual(self.e.pad_combo_draft, [])
        self.assertEqual(self.row(), "HOME + SELECT + START")

    def test_cancelar_o_dialogo_nao_grava(self):
        self.capture("home", (LB, 1), (RB, 1), (RB, 0))
        self.assertEqual(self.e.launcher_pad_combo, [], "o rascunho só vale ao Salvar")


class Persistencia(Base):
    def test_salvar_reabrir_e_grade_no_modo_controle(self):
        self.capture("home", (LB, 1), (RB, 1), (RB, 0))
        self.assertTrue(self.e.commit_remap_draft())
        self.assertEqual(json.loads(CONFIG.read_text())["launcher_pad_combo"], [LB, RB])
        self.e.keyboard_mouse_active = False
        self.e.update_button_action_labels()
        self.assertEqual(self.e.button_action_key_labels["launcher_shortcut"].get_label(), "LB + RB")
        reopened = cg.Editor()
        try:
            gui_support.pump(300)
            self.assertEqual(reopened.launcher_pad_combo, [LB, RB])
            reopened.save_config_keeps = reopened.collect_config()
            self.assertEqual(reopened.save_config_keeps["launcher_pad_combo"], [LB, RB],
                             "o Salvar da tela principal não pode descartar a combinação")
        finally:
            reopened.win.destroy()

    def test_monitor_le_a_combinacao_gravada(self):
        self.capture("home", (LB, 1), (RB, 1), (RB, 0))
        self.assertTrue(self.e.commit_remap_draft())
        from config.store import ConfigStore
        self.assertEqual(ConfigStore().load()["launcher_pad_combo"], [LB, RB])
