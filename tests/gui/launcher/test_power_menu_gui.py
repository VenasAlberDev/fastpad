"""Menu de energia no Launcher, pelo controle: suspender age direto, o resto pergunta, com NÃO escolhido."""
import threading
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from sound_support import record_sounds  # noqa: E402
from ui.launcher import power_menu, window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
from evdev import ecodes  # noqa: E402

APPS = [{"name": name, "command": "/bin/true", "arguments": ""} for name in ("Um", "Dois", "Tres")]


class PowerMenu(unittest.TestCase):
    def setUp(self):
        self.asked, self.error = [], None
        patch = mock.patch.object(power_menu.power, "perform", self.perform)
        patch.start()
        self.addCleanup(patch.stop)
        self.d = launcher_window.ControllerDialog(None, {**sample_config(), "applications": APPS})
        self.addCleanup(lambda: self.d.closed or self.d.close())
        self.d.show()
        gui_support.wait_shown(self.d.window)
        self.d.window_has_focus = True
        self.d.selection = 2

    def perform(self, action):
        self.asked.append(action)
        if self.error:
            raise RuntimeError(self.error)

    def until(self, condition):
        self.assertTrue(gui_support.pump_until(condition), "a condição não chegou a tempo")

    def press(self, name):
        self.d.window_has_focus = True          # sem gerenciador de janelas, o foco do Xvfb vai e volta
        code = self.d.button_mapping[name]
        self.d.last_axis_move = 0
        for value in (1, 0):
            self.d.process_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value, path=""))
        gui_support.pump(30)

    def wait_mode(self, mode):
        self.until(lambda: self.d.mode == mode and not self.d.view_transitioning)

    def open_menu(self):
        for way in ("dpad_up", "dpad_left", "confirm"):
            self.press(way)
        self.wait_mode("power")

    def selected(self):
        return [index for index, button in enumerate(self.d.power_buttons)
                if button.get_style_context().has_class("selected")]

    def test_suspender_e_o_primeiro_e_age_direto(self):
        self.open_menu()
        self.assertEqual(self.selected(), [0])
        self.press("confirm")
        self.until(lambda: self.d.closed)
        self.assertEqual(self.asked, ["suspend"])

    def test_as_outras_perguntam_e_o_aperto_repetido_nao_age(self):
        for steps, action in ((1, "reboot"), (2, "poweroff"), (3, "logout")):
            with self.subTest(action):
                self.asked.clear()
                self.open_menu()
                for _step in range(steps):
                    self.press("dpad_right")
                self.press("confirm")
                self.wait_mode("power-confirm")
                self.assertEqual(self.selected(), [1])
                self.press("confirm")               # NÃO
                self.wait_mode("power")
                self.assertEqual((self.asked, self.selected()), ([], [steps]))
                self.press("back")
                self.wait_mode("picker")

    def test_sim_age(self):
        self.open_menu()
        self.press("dpad_right")
        self.press("dpad_right")
        self.press("confirm")
        self.wait_mode("power-confirm")
        self.press("dpad_left")
        self.press("confirm")
        self.until(lambda: self.d.closed)
        self.assertEqual(self.asked, ["poweroff"])

    def test_b_volta_um_passo_e_o_aplicativo_segue_escolhido(self):
        self.open_menu()
        self.press("dpad_right")
        self.press("confirm")
        self.wait_mode("power-confirm")
        self.press("back")
        self.wait_mode("power")
        self.press("back")
        self.wait_mode("picker")
        self.assertEqual((self.d.selection, self.asked, self.d.closed), (2, [], False))

    def test_abre_de_qualquer_aba_e_volta_a_ela_que_para_enquanto_isso(self):
        for name in ("windows", "programs", "usage"):
            with self.subTest(name):
                tab = next(each for each in self.d.screens if each.id == name)
                self.d.show_screen(tab)
                gui_support.pump(100)
                self.d.focus_corner("power")
                self.press("confirm")
                self.wait_mode("power")
                self.assertIsNone(self.d.windows_source, "a lista de janelas seguiria relendo uma tela desfeita")
                if name == "usage":
                    gui_support.pump(300)           # a leitura que já estava a caminho
                    last = self.d.usage_last
                    gui_support.pump(1300)          # mede a cada segundo
                    self.assertIs(self.d.usage_last, last, "a medição seguiu com a aba fora da tela")
                self.press("back")
                self.wait_mode(tab.mode)
                self.assertIs(self.d.screen, tab)

    def test_sons(self):
        self.open_menu()
        heard = record_sounds(self)
        self.press("dpad_right")
        self.press("confirm")
        self.wait_mode("power-confirm")
        self.press("confirm")                       # NÃO
        self.wait_mode("power")
        self.press("back")
        self.wait_mode("picker")
        self.assertEqual(heard(), ["item_side", "press", "press", "back"])

    def test_x_y_e_select_nao_fazem_nada_no_menu(self):
        self.open_menu()
        for name in ("close", "edit", "select"):
            self.press(name)
        gui_support.pump(450)                       # SELECT espera pelo atalho global
        self.assertEqual((self.d.mode, self.asked, self.d.closed), ("power", [], False))

    def test_recusa_mostra_o_motivo_e_deixa_a_tela_aberta(self):
        self.error = "sem permissão"
        with mock.patch.object(launcher_window, "MessageDialog") as message:
            self.open_menu()
            self.press("confirm")
            self.until(lambda: message.called)
        self.assertIn("sem permissão", message.call_args.args[1])
        self.assertFalse(self.d.closed or self.d.power_in_flight)

    def ask_restart(self):
        self.open_menu()
        self.d.choose_power(1)
        self.wait_mode("power-confirm")

    def test_o_segundo_clique_de_um_clique_duplo_nao_e_o_sim(self):
        with mock.patch.object(power_menu, "clicked_by_mouse", lambda _button: True):
            self.ask_restart()
            self.d.power_buttons[0].clicked()
            gui_support.pump(100)
            self.assertEqual((self.asked, self.d.power_in_flight), ([], False))
            self.d.power_asked_at -= power_menu.DOUBLE_CLICK_SECONDS
            self.d.power_buttons[0].clicked()
            self.until(lambda: self.d.closed)
        self.assertEqual(self.asked, ["reboot"])

    def test_clique_na_tela_que_esta_saindo_nao_age(self):
        self.ask_restart()
        yes = self.d.power_buttons[0]
        self.press("back")
        self.assertTrue(self.d.view_transitioning)
        yes.clicked()
        self.wait_mode("power")
        suspend = self.d.power_buttons[0]
        self.press("back")
        self.assertTrue(self.d.view_transitioning)
        suspend.clicked()
        self.wait_mode("picker")
        self.assertEqual(self.asked, [])

    def test_a_espera_pela_resposta_aparece_e_a_tela_nao_sai_do_lugar(self):
        answer = threading.Event()
        self.addCleanup(answer.set)

        def slow(action):
            self.asked.append(action)
            answer.wait(20)
            raise RuntimeError("sem permissão")
        with mock.patch.object(power_menu.power, "perform", slow), \
                mock.patch.object(launcher_window, "MessageDialog") as message:
            self.open_menu()
            usual = self.d.hint_label.get_text()
            self.press("confirm")
            self.until(lambda: self.asked)
            self.assertNotEqual(self.d.hint_label.get_text(), usual)
            self.assertFalse(self.d.keyboard_grabbed, "a janela da senha precisa do teclado")
            for name in ("back", "dpad_right", "confirm"):
                self.press(name)
            self.assertEqual((self.d.mode, self.selected(), self.asked), ("power", [0], ["suspend"]))
            answer.set()
            self.until(lambda: message.called)
            self.assertEqual(self.d.hint_label.get_text(), usual)
        self.press("back")
        self.wait_mode("picker")

    def test_os_quatro_cabem_ate_na_menor_janela(self):
        for size in ((900, 550), (640, 400)):
            with self.subTest(size):
                self.d.window_size = size
                self.open_menu()
                row = self.d.power_buttons[0].get_parent()
                self.assertLessEqual(row.get_preferred_width()[1], size[0] - 2 * self.d.root.get_border_width())
                self.press("back")
                self.wait_mode("picker")


if __name__ == "__main__":
    unittest.main()
