"""Beta.7: digitar, apagar, concluir e cancelar no teclado virtual só com o controle."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config  # noqa: E402
from devices.gamepad_reader import PadInput  # noqa: E402
from evdev import ecodes  # noqa: E402
from input.gamepad import PadShortcut  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config.onscreen_keyboard import OnScreenKeyboard  # noqa: E402
from ui.gtk import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None


class KeyboardCase(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, sample_config())
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        self.dialog = self.e.build_app_dialog(("Jogo", "jogo", ""))
        self.addCleanup(self.dialog.destroy)
        self.dialog.show_all()
        self.name = self.dialog.app_dialog_parts["fields"][0]
        self.name.grab_focus()
        self.system = mock.Mock(return_value=(mock.Mock(**{"poll.return_value": None}), "onboard"))
        patcher = mock.patch("system.user_tools.start_virtual_keyboard", self.system)
        patcher.start()
        self.addCleanup(patcher.stop)
        gui_support.pump(150)

    def edit(self, steps, from_controller=True):
        """Confirma no campo do nome e roda `steps(teclado)` com o teclado aberto; devolve se ele abriu."""
        self.e.keyboard_mouse_active = not from_controller
        opened, errors = [], []

        def act():
            keyboard = self.e.active_window()
            if not isinstance(keyboard, OnScreenKeyboard):
                return GLib.SOURCE_REMOVE
            opened.append(keyboard)
            keyboard.connect("response", lambda *_: opened.append("fechou"))
            try:
                steps(keyboard)
            except Exception as exc:       # dentro do laço do GTK a falha não chegaria ao teste
                errors.append(exc)
            if "fechou" not in opened:
                keyboard.response(Gtk.ResponseType.CANCEL)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(250, act)
        self.e.dispatch_navigation("activate")
        gui_support.pump(300)
        if errors:
            raise errors[0]
        if from_controller:
            self.assertTrue(opened, "o teclado do programa não abriu")
        return bool(opened)

    def go(self, *actions):
        for action in actions:
            if action in ("activate", "back"):
                self.e.dispatch_navigation(action)
            else:
                self.e.dispatch_navigation("move", action)
            gui_support.pump(15)

    def reach(self, keyboard, label):
        """Vai até a tecla andando como o usuário: primeiro a linha, depois a coluna."""
        rows = [[button.get_label() for button in row] for row in keyboard.key_rows]
        row = next(index for index, labels in enumerate(rows) if label in labels)
        for _ in range(40):
            focus = keyboard.get_focus()
            here = next(i for i, buttons in enumerate(keyboard.key_rows) if focus in buttons)
            if here == row:
                break
            self.go("down" if here < row else "up")
        for _ in range(40):
            column = rows[row].index(keyboard.get_focus().get_label())
            if column == rows[row].index(label):
                return
            self.go("right" if column < rows[row].index(label) else "left")
        self.fail(f"não chegou em {label}")

    def type(self, keyboard, *labels):
        for label in labels:
            self.reach(keyboard, label)
            self.go("activate")


class Typing(KeyboardCase):
    def test_pelo_controle_abre_o_teclado_do_programa_mesmo_com_o_do_sistema(self):
        self.edit(lambda _keyboard: None)
        self.system.assert_not_called()

    def test_pelo_teclado_ou_mouse_continua_o_do_sistema(self):
        self.assertFalse(self.edit(lambda _keyboard: None, from_controller=False))
        self.system.assert_called_once_with()

    def test_digitar_apagar_e_concluir(self):
        self.edit(lambda keyboard: self.type(keyboard, "a", "7", "Espaço", "b", "Apagar", "x", "Concluir"))
        self.assertEqual(self.name.get_text(), "Jogoa7 x")

    def test_cancelar_desfaz(self):
        self.edit(lambda keyboard: self.type(keyboard, "Limpar", "a", "Cancelar"))
        self.assertEqual(self.name.get_text(), "Jogo")

    def test_voltar_desfaz(self):
        def steps(keyboard):
            self.type(keyboard, "a")
            self.go("back")
        self.edit(steps)
        self.assertEqual(self.name.get_text(), "Jogo")

    def test_as_quatro_direcoes_seguem_a_posicao_na_tela(self):
        def steps(keyboard):
            self.reach(keyboard, "q")
            for direction, label in (("right", "w"), ("down", "s"), ("left", "a"), ("up", "q"), ("up", "1"), ("up", "1")):
                self.go(direction)
                self.assertEqual(keyboard.get_focus().get_label(), label, direction)
        self.edit(steps)

    def test_foco_volta_ao_campo(self):
        self.edit(lambda keyboard: self.type(keyboard, "a", "Concluir"))
        self.assertIs(self.dialog.get_focus(), self.name)

    def test_cancelar_no_meio_da_lista_de_teclas_especiais(self):
        self.edit(lambda keyboard: self.type(keyboard, "Maiúsculas", "Q", "Acentos", "É", "Cancelar"))
        self.assertEqual(self.name.get_text(), "Jogo")


class Extras(KeyboardCase):
    def test_maiusculas_acentos_e_simbolos(self):
        self.edit(lambda keyboard: self.type(
            keyboard, "Limpar", "Maiúsculas", "Q", "Acentos", "É", "Maiúsculas", "ã", "Símbolos", "&", "Símbolos", "ç",
            "Concluir"))
        self.assertEqual(self.name.get_text(), "QÉã&ç")

    def test_paginas_tem_o_mesmo_tamanho_e_nenhuma_tecla_repetida(self):
        sizes = {tuple(map(len, rows)) for rows in OnScreenKeyboard.PAGES.values()}
        self.assertEqual(sizes, {(10, 10, 10, 10)})
        for rows in OnScreenKeyboard.PAGES.values():
            keys = "".join(rows)
            self.assertEqual(len(set(keys)), len(keys))

    def test_todo_caractere_de_uma_linha_de_comando(self):
        keys = {key for rows in OnScreenKeyboard.PAGES.values() for key in "".join(rows)}
        self.assertEqual(set("abcdefghijklmnopqrstuvwxyz0123456789-_./:=,;'\"\\~$&|<>()[]{}*?!#%+@^`") - keys, set())

    def test_mover_o_cursor_digita_e_apaga_no_meio(self):
        self.edit(lambda keyboard: self.type(keyboard, "◀", "◀", "x", "▶", "Apagar", "Concluir"))
        self.assertEqual(self.name.get_text(), "Joxo")

    def test_cursor_para_nas_pontas(self):
        self.edit(lambda keyboard: self.type(keyboard, "▶", "a", *["◀"] * 9, "Apagar", "b", "Concluir"))
        self.assertEqual(self.name.get_text(), "bJogoa")

    def press(self, *codes):
        for code in codes:
            for value in (1, 0):
                self.e.handle_controller_event(PadInput(ecodes.EV_KEY, code, value, 0.0))
            gui_support.pump(40)

    def test_botoes_do_controle_agem_sem_passar_pelas_teclas(self):
        def steps(_keyboard):
            # X apaga, Y espaço, LB e RB movem o cursor, A digita a tecla em foco (q), START conclui
            self.press(307, 308, ecodes.BTN_TL, 304, ecodes.BTN_TR, 304, 315)
            gui_support.pump(PadShortcut.DEFER_MS + 100)
        self.edit(steps)
        self.assertEqual(self.name.get_text(), "Jogq q")

    def test_fora_do_teclado_os_botoes_continuam_iguais(self):
        self.e.active_window = lambda: self.dialog
        seen = []
        self.e.dispatch_navigation = lambda *args: seen.append(args) and False
        self.press(307, 308, ecodes.BTN_TL)
        self.assertEqual(seen, [("back",), ("activate",)])
