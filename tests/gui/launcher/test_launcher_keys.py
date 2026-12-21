"""0.10.18: o Launcher executa as teclas DEFINIDAS (keyboard_mapping), e as legendas mostram essas teclas."""
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()
from input import keyboard as keyboard_mapping  # noqa: E402
from gi.repository import Gdk  # noqa: E402

BASE = dict(sample_config())
BASE["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""},
                        {"name": "Dois", "command": "/bin/true", "arguments": ""},
                        {"name": "Tres", "command": "/bin/true", "arguments": ""}]


def key(name, state=0):
    return types.SimpleNamespace(keyval=Gdk.keyval_from_name(name), state=Gdk.ModifierType(state))


class LauncherKeys(unittest.TestCase):
    def make(self, mapping=None):
        config = dict(BASE)
        if mapping is not None:
            config["keyboard_mapping"] = mapping
        d = launcher_window.ControllerDialog(None, config)
        d.show()
        gui_support.pump(300)
        self.dialogs.append(d)
        self.calls = []
        d.edit_selected_app = lambda *a: self.calls.append("edit")
        d.open_settings = lambda *a: self.calls.append("settings")
        d.close_selected_app = lambda *a: self.calls.append("close") or False
        return d

    def setUp(self):
        self.dialogs = []

    def tearDown(self):
        for d in self.dialogs:
            if not d.closed:
                d.close()

    # --- padrão
    def test_padrao_edit_y_settings_s_close_x(self):
        d = self.make()
        for name in ("y", "s", "x"):
            self.assertTrue(d.on_key(None, key(name)))
        self.assertEqual(self.calls, ["edit", "settings", "close"])

    def test_maiusculas_tambem_valem(self):
        d = self.make()
        d.on_key(None, key("Y", Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(self.calls, ["edit"])

    def test_setas_e_enter_continuam(self):
        d = self.make()
        d.on_key(None, key("Right"))
        self.assertEqual(d.selection, 1)
        d.on_key(None, key("Left"))
        self.assertEqual(d.selection, 0)
        for name in ("Up", "Down"):                      # cima vai à engrenagem; baixo volta ao mesmo aplicativo
            self.assertTrue(d.on_key(None, key(name)))
            self.assertEqual(d.selection, 0)
        d.on_key(None, key("Return"))
        gui_support.pump_until(lambda: d.mode == "confirm", 2000)
        self.assertEqual(d.mode, "confirm")

    # --- teclas redefinidas
    MAP = {"edit": "e", "settings": "F2", "close": "q", "back": "BackSpace", "confirm": "space",
           "left": "a", "right": "d", "up": "w", "down": "s"}

    def test_teclas_redefinidas_acionam_as_acoes(self):
        d = self.make(self.MAP)
        for name in ("e", "F2", "q"):
            d.on_key(None, key(name))
        self.assertEqual(self.calls, ["edit", "settings", "close"])

    def test_teclas_antigas_deixam_de_acionar_quando_redefinidas(self):
        d = self.make(self.MAP)
        for name in ("y", "x"):
            d.on_key(None, key(name))
        self.assertEqual(self.calls, [])
        d.on_key(None, key("Escape"))                    # Esc não é mais "voltar"
        self.assertFalse(d.closed)
        self.assertEqual(d.focus_target, "apps")

    def test_navegacao_redefinida(self):
        d = self.make(self.MAP)
        d.on_key(None, key("d"))
        self.assertEqual(d.selection, 1)
        d.on_key(None, key("a"))
        self.assertEqual(d.selection, 0)
        d.on_key(None, key("s"))                         # "down" redefinido para S
        self.assertEqual(d.selection, 0)
        self.assertEqual(self.calls, [], "S deixou de abrir as configurações")

    def test_voltar_redefinido_sai_direto(self):
        # 0.10.21: o B/voltar fecha o Launcher no 1º toque (não há mais a etapa de desselecionar)
        d = self.make(self.MAP)
        d.on_key(None, key("BackSpace"))
        self.assertTrue(d.closed)

    def test_confirmar_redefinido_na_tela_principal(self):
        d = self.make(self.MAP)
        d.on_key(None, key("space"))
        gui_support.pump_until(lambda: d.mode == "confirm", 2000)
        self.assertEqual(d.mode, "confirm")

    def test_na_confirmacao_a_tecla_fechar_alterna_nao_perguntar(self):
        d = self.make(self.MAP)
        d.choose_app(0)
        gui_support.pump_until(lambda: d.mode == "confirm" and not d.view_transitioning, 2000)
        before = d.confirm_checkbox.get_active()
        d.on_key(None, key("q"))
        self.assertNotEqual(d.confirm_checkbox.get_active(), before)
        self.assertEqual(self.calls, [], "na confirmação a tecla não fecha aplicativo")

    def test_configuracoes_so_no_seletor(self):
        d = self.make()
        d.choose_app(0)
        gui_support.pump_until(lambda: d.mode == "confirm" and not d.view_transitioning, 2000)
        d.on_key(None, key("s"))
        self.assertEqual(self.calls, [])

    # --- legendas
    def test_legendas_mostram_as_teclas_definidas(self):
        d = self.make(self.MAP)
        text = d.hint_label.get_text()
        for expected in ("A / D", "ESPAÇO", "E: Editar", "F2: configurações", "Q: fechar app", "⌫: sair"):
            self.assertIn(expected, text)
        self.assertEqual(d.settings_key_hint.get_text(), "F2")
        self.assertEqual(d.settings_button.get_tooltip_text(), "Configurações (F2)")

    def test_legendas_do_teclado_coincidem_com_o_que_as_teclas_fazem(self):
        """Para cada ação citada na dica, a tecla anunciada realmente aciona a ação."""
        d = self.make(self.MAP)
        kb = d.keyboard_mapping
        text = d.hint_label.get_text()
        expected = {"edit": "edit", "settings": "settings", "close": "close"}
        for action, call in expected.items():
            self.calls.clear()
            self.assertIn(keyboard_mapping.key_label(kb[action]), text)
            d.on_key(None, key(kb[action]))
            self.assertEqual(self.calls, [call])

    def test_mapeamento_invalido_no_config_cai_no_padrao(self):
        d = self.make({"edit": "", "close": 3, "confirm": "Shift_L"})
        self.assertEqual(d.keyboard_mapping["edit"], "y")
        self.assertEqual(d.keyboard_mapping["close"], "x")
        self.assertEqual(d.keyboard_mapping["confirm"], "Return")
