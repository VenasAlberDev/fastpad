"""Aviso de erro sobre o Launcher: o controle responde a ele, e a tela de trás não age."""
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from ui.gtk import GLib  # noqa: E402
from ui.launcher import power_menu, window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
from evdev import ecodes  # noqa: E402

APPS = [{"name": name, "command": "/bin/true", "arguments": ""} for name in ("Um", "Dois", "Tres")]


class Warning(unittest.TestCase):
    def setUp(self):
        self.d = launcher_window.ControllerDialog(None, {**sample_config(), "applications": APPS})
        self.addCleanup(lambda: self.d.closed or self.d.close())
        self.d.show()
        gui_support.wait_shown(self.d.window)
        self.seen = []

    def press(self, name):
        self.d.window_has_focus = True          # sem gerenciador de janelas, o foco do Xvfb vai e volta
        for value in (1, 0):
            self.d.process_event(types.SimpleNamespace(
                type=ecodes.EV_KEY, code=self.d.button_mapping[name], value=value, path=""))

    def when_warned(self, *steps):
        """O aviso roda o próprio laço do GTK: o que se faz com ele aberto precisa ser agendado antes."""
        pending = list(steps)

        def step():
            if self.d.warning is None or not self.d.warning.get_mapped():
                return GLib.SOURCE_CONTINUE
            self.seen.append(self.d.warning)
            pending.pop(0)()
            return bool(pending)
        source = GLib.timeout_add(60, step)
        # Sem resposta, o teste falha em vez de ficar preso no laço do aviso.
        rescue = GLib.timeout_add(8000, lambda: self.d.warning and self.d.warning.response(0))
        self.addCleanup(lambda: [GLib.source_remove(item) for item in (source, rescue)
                                 if GLib.MainContext.default().find_source_by_id(item)])

    def refuse(self, *steps):
        self.asked = []

        def perform(action):
            self.asked.append(action)
            raise RuntimeError("sem permissão")
        patch = mock.patch.object(power_menu.power, "perform", perform)
        patch.start()
        self.addCleanup(patch.stop)
        self.d.open_power_menu()
        self.assertTrue(gui_support.pump_until(lambda: self.d.mode == "power" and not self.d.view_transitioning))
        self.when_warned(*steps)
        self.d.choose_power(0)
        self.assertTrue(gui_support.pump_until(lambda: self.seen and self.d.warning is None))
        gui_support.pump(100)

    def test_a_e_b_fecham_o_aviso_sem_agir_na_tela_de_tras(self):
        for name in ("confirm", "back"):
            with self.subTest(name):
                self.seen.clear()
                self.refuse(lambda: self.press("dpad_right"), lambda name=name: self.press(name))
                self.assertEqual(len(self.seen), 2, "o aviso não respondeu ao botão")
                self.assertEqual((self.asked, self.d.mode, self.d.selection), (["suspend"], "power", 0))
                self.d.back_to_picker()
                self.assertTrue(gui_support.pump_until(lambda: self.d.mode == "picker" and not self.d.view_transitioning))

    def test_o_foco_que_vai_para_o_aviso_nao_solta_o_controle(self):
        def lose_focus():
            self.d.window_has_focus = True
            self.d.on_window_focus_out()
            self.kept = self.d.window_has_focus
        self.refuse(lose_focus, lambda: self.press("confirm"))
        self.assertTrue(self.kept)

    def test_fechar_o_launcher_fecha_o_aviso(self):
        self.refuse(self.d.close)
        self.assertTrue(self.d.closed)

    def test_aplicativo_que_nao_abre_avisa_do_mesmo_jeito(self):
        self.when_warned(lambda: self.press("confirm"))
        self.d.current_app = APPS[0]
        with mock.patch.object(launcher_window.app_actions, "launch", side_effect=OSError("sumiu")) as launch:
            self.d.launch()
            gui_support.pump(100)
        self.assertEqual((launch.call_count, len(self.seen), self.d.closed), (1, 1, False))


if __name__ == "__main__":
    unittest.main()
