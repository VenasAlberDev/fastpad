"""0.12.0 (lógica pura): combinações de duas teclas comuns, captura por segurar/soltar e atalhos do desktop."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from input import keyboard as km  # noqa: E402

CTRL, ALT, SHIFT, SUPER = 29, 56, 42, 125
F1, F2, F3, F4, F5 = 59, 60, 61, 62, 63
KEY_T, KEY_L, KEY_TAB = 20, 38, 15


class FakeEcodes:
    KEY = {F1: "KEY_F1", F2: "KEY_F2", F3: "KEY_F3", F5: "KEY_F5", KEY_T: "KEY_T", KEY_L: "KEY_L", KEY_TAB: "KEY_TAB",
           CTRL: "KEY_LEFTCTRL", ALT: "KEY_LEFTALT", 111: "KEY_DELETE", 1: "KEY_ESC"}


class DuasTeclasComuns(unittest.TestCase):
    def test_duas_teclas_comuns_sao_uma_combinacao(self):
        self.assertTrue(km.is_real_combo([F1, F2]))
        self.assertIsNone(km.validate_combo([F1, F2]))

    def test_regras_que_continuam_valendo(self):
        self.assertTrue(km.is_real_combo([CTRL, KEY_L]))
        self.assertFalse(km.is_real_combo([F1]), "uma tecla só não é combinação")
        self.assertFalse(km.is_real_combo([CTRL, ALT]), "só modificadoras não dá para captar nem disparar")
        self.assertFalse(km.is_real_combo([]))
        self.assertIsNotNone(km.validate_combo([CTRL, ALT]))

    def test_no_maximo_quatro_teclas(self):
        self.assertIsNone(km.validate_combo([CTRL, ALT, F1, F2]))
        self.assertIsNotNone(km.validate_combo([CTRL, ALT, F1, F2, F3]))

    def test_dispara_quando_a_ultima_tecla_completa_nas_duas_ordens(self):
        self.assertTrue(km.combo_triggered([F1, F2], {F1, F2}, F2))
        self.assertTrue(km.combo_triggered([F1, F2], {F1, F2}, F1))
        self.assertFalse(km.combo_triggered([F1, F2], {F1}, F1), "incompleta")
        self.assertFalse(km.combo_triggered([F1, F2], {F1, F2, F3}, F3), "tecla alheia não dispara")

    def test_rotulo_lista_todas_as_teclas(self):
        self.assertEqual(km.hotkey_label(F2, None, FakeEcodes, combo=[F1, F2]), "F1 + F2")
        self.assertEqual(km.hotkey_label(KEY_L, "l", FakeEcodes, combo=[CTRL, ALT, KEY_L]), "CTRL + ALT + L")
        self.assertEqual(km.hotkey_label(F2, "F2", FakeEcodes, combo=[CTRL, F1, F2]), "CTRL + F1 + F2")

    def test_combo_a_partir_das_teclas_seguradas(self):
        # modificadoras primeiro (ordem CTRL, ALT, SHIFT, SUPER), depois as comuns na ordem em que foram pressionadas
        self.assertEqual(km.combo_from_held([ALT, F2, CTRL], F1), [CTRL, ALT, F2, F1])
        self.assertEqual(km.combo_from_held([], F1), [F1])
        self.assertEqual(km.combo_from_held([F1], F2), [F1, F2])
        self.assertEqual(km.combo_from_held([97, F1], F2), [CTRL, F1, F2], "Ctrl direito vale como Ctrl")


class ComboCaptureTests(unittest.TestCase):
    def setUp(self):
        self.cap = km.ComboCapture()

    def test_so_modificadoras_espera(self):
        state = self.cap.press(CTRL)
        self.assertEqual((state.kind, state.combo), ("modifiers", [CTRL]))
        state = self.cap.press(ALT)
        self.assertEqual((state.kind, state.combo), ("modifiers", [CTRL, ALT]))

    def test_modificadora_mais_tecla_fecha_na_hora(self):
        self.cap.press(CTRL)
        state = self.cap.press(KEY_L)
        self.assertEqual((state.kind, state.combo), ("combo", [CTRL, KEY_L]))

    def test_tecla_sozinha_fica_pendente(self):
        state = self.cap.press(F1)
        self.assertEqual((state.kind, state.combo), ("single", [F1]))

    def test_segunda_tecla_comum_com_a_primeira_segurada_fecha_a_combinacao(self):
        self.cap.press(F1)
        state = self.cap.press(F2)
        self.assertEqual((state.kind, state.combo), ("combo", [F1, F2]))

    def test_soltar_a_tecla_sozinha_entrega_o_que_estava_pendente(self):
        self.cap.press(F1)
        released = self.cap.release(F1)
        self.assertEqual((released.kind, released.combo), ("single", [F1]))
        self.assertEqual(self.cap.held, [])

    def test_soltar_depois_de_combinacao_nao_entrega_nada(self):
        self.cap.press(F1)
        self.cap.press(F2)
        self.assertIsNone(self.cap.release(F2))

    def test_repeticao_do_mesmo_evento_vindo_do_gtk_e_do_evdev_nao_duplica(self):
        self.cap.press(F1)
        state = self.cap.press(F1)
        self.assertEqual((state.kind, state.combo), ("single", [F1]))
        self.assertEqual(self.cap.held, [F1])
        self.cap.release(F1)
        self.assertIsNone(self.cap.release(F1))

    def test_codigo_invalido_e_ignorado(self):
        self.assertIsNone(self.cap.press(0))
        self.assertIsNone(self.cap.press(None))
        self.assertEqual(self.cap.held, [])

    def test_soltar_modificadora_antes_da_tecla_volta_a_esperar(self):
        self.cap.press(CTRL)
        self.cap.release(CTRL)
        state = self.cap.press(F1)
        self.assertEqual(state.kind, "single")


class AtalhosDoDesktop(unittest.TestCase):
    def setUp(self):
        from system.desktop import cinnamon, shortcuts
        self.shortcuts, self.cinnamon = shortcuts, cinnamon

    def find_conflict(self, combo, name_of, system):
        """No Cinnamon, com `system` no lugar do que o gsettings devolveria."""
        desktop = self.cinnamon.CinnamonDesktop(lambda: system)
        return self.shortcuts.find_conflict(combo, name_of, desktop.shortcuts())

    def name_of(self, code):
        return self.shortcuts.key_name_from_evdev(code, FakeEcodes)

    def test_nome_da_tecla_pelo_evdev(self):
        self.assertEqual(self.name_of(KEY_T), "t")
        self.assertEqual(self.name_of(KEY_TAB), "tab")
        self.assertEqual(self.name_of(F1), "f1")
        self.assertEqual(self.name_of(111), "delete")
        self.assertEqual(self.name_of(1), "escape")

    def test_terminal_e_alt_tab_sao_recusados(self):
        self.assertIn("terminal", self.find_conflict([CTRL, ALT, KEY_T], self.name_of, system={}).lower())
        self.assertIsNotNone(self.find_conflict([ALT, KEY_TAB], self.name_of, system={}))

    def test_ctrl_alt_l_trava_a_tela_no_cinnamon(self):
        self.assertIsNotNone(self.find_conflict([CTRL, ALT, KEY_L], self.name_of, system={}))

    def test_modificadora_direita_vale_a_mesma(self):
        self.assertIsNotNone(self.find_conflict([97, 100, KEY_T], self.name_of, system={}))

    def test_atalhos_comuns_de_aplicativos(self):
        self.assertIsNotNone(self.find_conflict([CTRL, 46], lambda c: "c", system={}), "Ctrl+C")

    def test_combinacao_livre_passa(self):
        self.assertIsNone(self.find_conflict([CTRL, ALT, F5], self.name_of, system={}))
        self.assertIsNone(self.find_conflict([F1, F2], self.name_of, system={}))

    def test_atalhos_do_sistema_lidos_do_gsettings_tambem_valem(self):
        system = {"ctrl+alt+f5": "atalho do sistema (meu-atalho)"}
        self.assertIn("meu-atalho", self.find_conflict([CTRL, ALT, F5], self.name_of, system=system))

    def test_aceleradores_do_gsettings(self):
        p = self.shortcuts.parse_accelerator
        self.assertEqual(p("<Primary><Alt>t"), "ctrl+alt+t")
        self.assertEqual(p("<Control><Shift>Tab"), "ctrl+shift+tab")
        self.assertEqual(p("<Super>L"), "super+l")
        self.assertEqual(p("<Alt>F4"), "alt+f4")
        self.assertIsNone(p("XF86AudioMute"))
        self.assertIsNone(p("disabled"))
        self.assertIsNone(p("Print"), "sem modificadora não interessa a combinações")

    def test_leitura_do_gsettings_com_saida_falsa(self):
        outputs = {
            ("gsettings", "list-recursively", "org.cinnamon.desktop.keybindings.wm"):
                "org.cinnamon.desktop.keybindings.wm switch-windows ['<Alt>Tab', '<Super>Tab']\n"
                "org.cinnamon.desktop.keybindings.wm close ['<Alt>F4']\n",
            ("gsettings", "list-recursively", "org.cinnamon.desktop.keybindings"):
                "org.cinnamon.desktop.keybindings custom-list ['__dummy__', 'custom0']\n",
            ("gsettings", "get", "org.cinnamon.desktop.keybindings", "custom-list"): "['__dummy__', 'custom0']\n",
            ("gsettings", "get",
             "org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom0/",
             "binding"): "['<Primary><Alt>y']\n",
        }

        class Result:
            def __init__(self, out):
                self.stdout, self.returncode = out, 0

        def run(cmd, **_kw):
            return Result(outputs.get(tuple(cmd), ""))
        found = self.cinnamon.load_system_bindings(run=run)
        self.assertIn("alt+tab", found)
        self.assertIn("alt+f4", found)
        self.assertIn("ctrl+alt+y", found)
        self.assertIn("switch-windows", found["alt+tab"])

    def test_sem_gsettings_devolve_vazio_sem_levantar(self):
        def run(cmd, **_kw):
            raise FileNotFoundError("gsettings")
        self.assertEqual(self.cinnamon.load_system_bindings(run=run), {})

    def test_variavel_de_ambiente_desliga_a_leitura(self):
        import os
        os.environ["FASTPAD_NO_GSETTINGS"] = "1"
        try:
            def run(cmd, **_kw):
                raise AssertionError("não deveria executar nada")
            self.assertEqual(self.cinnamon.load_system_bindings(run=run), {})
        finally:
            del os.environ["FASTPAD_NO_GSETTINGS"]
