"""0.10.16 item 5 (lógica pura): modo de entrada → legendas, e filtro de ruído."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from input import mode as im  # noqa: E402
from input.buttons import button_label  # noqa: E402
from launcher import rules  # noqa: E402
from ui import hints  # noqa: E402

# Y é tecla real do Launcher (edita); A/B/SELECT/START/HOME são botões só do controle.
GAMEPAD_BUTTON_WORDS = re.compile(r"\b(SELECT|START|HOME|SEL)\b|\b[AB]:")
KEYBOARD_ONLY_WORDS = re.compile(r"\b(Enter|Esc|Tab|Espaço)\b|\bclique\b|[Tt]eclado")


class Tracker(unittest.TestCase):
    def test_modo_inicial_e_notificacao_somente_na_mudanca(self):
        events = []
        t = im.InputModeTracker(im.GAMEPAD, events.append)
        self.assertEqual(t.mode, im.GAMEPAD)
        self.assertFalse(t.note_gamepad())            # já era controle
        self.assertTrue(t.note_keyboard())
        self.assertFalse(t.note_keyboard())
        self.assertTrue(t.note_gamepad())
        self.assertEqual(events, [im.KEYBOARD, im.GAMEPAD])

    def test_modo_invalido_cai_em_teclado(self):
        self.assertEqual(im.InputModeTracker("xyz").mode, im.KEYBOARD)
        t = im.InputModeTracker(im.GAMEPAD)
        self.assertFalse(t.set_mode("xyz"))
        self.assertEqual(t.mode, im.GAMEPAD)

    def test_tremor_do_ponteiro_nao_troca_para_mouse(self):
        t = im.InputModeTracker(im.GAMEPAD)
        for i in range(50):
            t.note_pointer(100 + (i % 2), 100)        # 1 px de vai-e-vem
        self.assertEqual(t.mode, im.GAMEPAD)

    def test_primeiro_evento_so_fixa_origem_e_movimento_real_troca(self):
        t = im.InputModeTracker(im.GAMEPAD)
        self.assertFalse(t.note_pointer(500, 500))    # janela abriu sob o ponteiro parado
        self.assertEqual(t.mode, im.GAMEPAD)
        self.assertTrue(t.note_pointer(520, 500))
        self.assertEqual(t.mode, im.KEYBOARD)

    def test_voltar_ao_controle_reinicia_a_origem_do_ponteiro(self):
        t = im.InputModeTracker(im.KEYBOARD)
        t.note_pointer(0, 0); t.note_pointer(50, 0)
        t.note_gamepad()
        self.assertEqual(t.mode, im.GAMEPAD)
        self.assertFalse(t.note_pointer(60, 0))       # nova origem
        self.assertTrue(t.note_pointer(90, 0))

    def test_tecla_sempre_troca_para_teclado(self):
        t = im.InputModeTracker(im.GAMEPAD)
        self.assertTrue(t.note_keyboard())


class Intent(unittest.TestCase):
    def test_botao_so_no_pressionar(self):
        self.assertTrue(im.gamepad_event_is_intentional("key", 1))
        self.assertFalse(im.gamepad_event_is_intentional("key", 0))
        self.assertFalse(im.gamepad_event_is_intentional("key", 2))   # auto-repeat

    def test_direcional_digital(self):
        self.assertTrue(im.gamepad_event_is_intentional("hat", -1))
        self.assertTrue(im.gamepad_event_is_intentional("hat", 1))
        self.assertFalse(im.gamepad_event_is_intentional("hat", 0))

    def test_analogico_ruido_nao_conta(self):
        self.assertFalse(im.gamepad_event_is_intentional("axis", 0, 0.02))
        self.assertFalse(im.gamepad_event_is_intentional("axis", 0, -0.2))
        self.assertTrue(im.gamepad_event_is_intentional("axis", 0, 0.6))
        self.assertTrue(im.gamepad_event_is_intentional("axis", 0, -0.9))
        self.assertFalse(im.gamepad_event_is_intentional("axis", 0, None))

    def test_tipo_desconhecido(self):
        self.assertFalse(im.gamepad_event_is_intentional("outro", 1))


class Legends(unittest.TestCase):
    def test_rotulos_dos_botoes(self):
        self.assertEqual([button_label(c) for c in (304, 305, 307, 308, 314, 315, 316)],
                         ["A", "B", "X", "Y", "SELECT", "START", "HOME"])
        self.assertEqual(button_label("lixo"), "BOTÃO")

    def test_dica_principal_equivalente_de_teclado(self):
        pad, kb = hints.picker_hint(im.GAMEPAD), hints.picker_hint(im.KEYBOARD)
        self.assertIn("A: abrir", pad)
        self.assertIn("ENTER", kb)               # ação do A no teclado
        self.assertNotIn("A: abrir", kb)

    def test_teclado_cita_so_teclas_do_mapeamento_e_nenhum_botao_de_controle(self):
        for text in (hints.picker_hint(im.KEYBOARD), hints.confirm_hint(im.KEYBOARD)):
            self.assertIsNone(GAMEPAD_BUTTON_WORDS.search(text), text)
        custom = {"confirm": "space", "edit": "e", "close": "q", "settings": "F2", "back": "BackSpace",
                  "left": "a", "right": "d", "up": "w", "down": "s"}
        picker = hints.picker_hint(im.KEYBOARD, None, None, custom)
        for expected in ("A / D", "ESPAÇO", "E: Editar", "F2: configurações", "Q: fechar app", "⌫: sair"):
            self.assertIn(expected, picker)
        self.assertNotIn("ENTER", picker)
        self.assertNotIn("ESC", picker)
        confirm = hints.confirm_hint(im.KEYBOARD, None, None, custom)
        self.assertIn("Q: não perguntar novamente", confirm)
        self.assertIn("⌫: voltar", confirm)

    def test_controle_nao_mostra_teclas_de_teclado(self):
        for text in (hints.picker_hint(im.GAMEPAD), hints.confirm_hint(im.GAMEPAD)):
            self.assertIsNone(KEYBOARD_ONLY_WORDS.search(text), text)

    def test_legendas_do_controle_seguem_o_remapeamento(self):
        mapping = {"confirm": 305, "back": 304, "edit": 307, "close": 308, "select": 315}
        text = hints.picker_hint(im.GAMEPAD, mapping)
        self.assertIn("B: abrir", text)
        self.assertIn("X: Editar", text)
        self.assertIn("START: configurações", text)
        self.assertIn("Y: fechar app", text)
        self.assertIn("A: sair", text)

    def test_engrenagem_mostra_o_botao_ou_a_tecla_definidos(self):
        self.assertEqual(hints.settings_badge(im.GAMEPAD), "SEL")
        self.assertEqual(hints.settings_badge(im.KEYBOARD), "S")
        self.assertEqual(hints.settings_badge(im.KEYBOARD, None, None, {"settings": "F2"}), "F2")
        self.assertEqual(hints.settings_badge(im.GAMEPAD, {"select": 315}), "START")
        self.assertEqual(hints.settings_tooltip(im.GAMEPAD), "Configurações (Select)")
        self.assertEqual(hints.settings_tooltip(im.KEYBOARD), "Configurações (S)")
        self.assertEqual(hints.settings_tooltip(im.KEYBOARD, None, None, {"settings": "F2"}), "Configurações (F2)")

    def test_glifo_da_confirmacao(self):
        self.assertEqual(hints.confirm_glyph(im.GAMEPAD), "X")
        self.assertEqual(hints.confirm_glyph(im.GAMEPAD, {"close": 308}), "Y")
        self.assertEqual(hints.confirm_glyph(im.KEYBOARD, {"close": 308}), "X")   # tecla X, não o botão remapeado
        self.assertEqual(hints.confirm_glyph(im.KEYBOARD, None, None, {"close": "q"}), "Q")

    def test_ajuda_por_modo(self):
        pad, kb = hints.help_text(im.GAMEPAD), hints.help_text(im.KEYBOARD)
        self.assertIn("direcional ou analógico", pad)
        self.assertIn("ENTER", kb)
        self.assertNotIn("direcional ou analógico", kb)
        self.assertNotIn("Confirmar: A", kb)

    def test_toda_acao_de_teclado_citada_nas_dicas_tem_efeito_no_seletor(self):
        """As regras dão um passo ou uma intenção a cada ação; a tecla de verdade na tela fica em
        test_launcher_keys.py e test_launcher_directions_gui.py."""
        for action in ("left", "right"):
            self.assertIn(rules.navigation_step("picker", "apps", action), (-1, 1), action)
        for action in ("confirm", "edit", "settings", "close", "back"):
            self.assertIsNotNone(rules.action_intent(rules.keyboard_key_action(action, "picker"), "picker", 0), action)
