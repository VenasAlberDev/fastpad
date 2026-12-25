"""1.0.0-beta.7: atalho próprio do aplicativo apertado com o Launcher em foco (ele captura o controle)."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import test_shortcut_toggle_gui as base  # noqa: E402
from input.gamepad import PadShortcut  # noqa: E402
from launcher import app_actions  # noqa: E402

A, B, LB, RB, SELECT, START, HOME_BTN = 304, 305, 310, 311, 314, 315, 316


class AppShortcut(unittest.TestCase):
    def make(self, buttons, global_combo=()):
        apps = [{"name": "Um", "command": "/bin/um"}, {"name": "Dois", "command": "/bin/dois",
                                                       "shortcut_buttons": list(buttons)}]
        dialog = base.launcher_window.ControllerDialog(
            None, {**base.CONFIG, "applications": apps, "launcher_pad_combo": list(global_combo)})
        self.addCleanup(lambda: dialog.closed or dialog.close())
        dialog.show()
        gui_support.pump(200)
        dialog.window_has_focus = True
        dialog.window.is_active = lambda: True
        self.started, self.raised, self.acted = [], [], []
        for name, seen in (("launch", self.started), ("bring_to_front", self.raised)):
            patch = mock.patch.object(app_actions, name, lambda app, seen=seen, **_options: seen.append(app["name"]) or True)
            patch.start()
            self.addCleanup(patch.stop)
        dialog.activate_picker_selection = lambda *_a: self.acted.append("confirmar")
        dialog._perform_start_action = lambda *_a: self.acted.append("start")
        dialog._perform_select_action = lambda *_a: self.acted.append("select")
        return dialog

    def press(self, dialog, *codes):
        """Aperta os botões juntos, sem rodar o laço entre eles: com a CPU ocupada, uma pausa curta passava dos
        DEFER_MS e START agia sozinho antes do segundo botão. Depois, espera o resultado e mais o adiamento inteiro,
        para conferir que nada age atrasado."""
        for code in codes:
            dialog.process_event(base.key(code))
        gui_support.pump_until(lambda: dialog.closed or self.acted or self.started or self.raised, 3000)
        gui_support.pump(PadShortcut.DEFER_MS + 200)

    def test_abre_o_aplicativo_do_atalho_sem_confirmar_e_fecha(self):
        for buttons in ([HOME_BTN, A], [START, A], [SELECT, A], [LB, A, B]):
            for global_combo in ((), (LB, RB)):
                with self.subTest(buttons=buttons, global_combo=global_combo):
                    dialog = self.make(buttons, global_combo)
                    self.press(dialog, *buttons)
                    self.assertEqual((self.started, self.raised, self.acted, dialog.closed),
                                     (["Dois"], [], [], True))

    def test_ja_aberto_vem_para_a_frente(self):
        dialog = self.make([LB, A])
        dialog.running_app_indices = {1}
        self.press(dialog, LB, A)
        self.assertEqual((self.started, self.raised, dialog.closed), ([], ["Dois"], True))

    def test_start_sozinho_continua_agindo(self):
        for global_combo in ((), (LB, RB)):
            with self.subTest(global_combo=global_combo):
                dialog = self.make([START, A], global_combo)
                self.press(dialog, START)
                self.assertEqual((self.started, self.acted, dialog.closed), ([], ["start"], False))
