"""Janela "Tela de login…": as três escolhas, o que cada uma pede ao sistema e o que a janela diz depois."""
import unittest

import gui_support

gui_support.bootstrap()

from system import system_setup  # noqa: E402
from system.system_setup import LOGIN, LOGIN_OFF, LOGIN_ON_BUTTON, OUTDATED, READY, Outcome, State  # noqa: E402
from ui.config.login_setup import LoginSetupDialog  # noqa: E402


class Janela(unittest.TestCase):
    def open(self, choice=LOGIN_OFF, item=READY):
        self.choice, self.asked, self.outcome = choice, [], Outcome("done")

        def run(action, items):
            self.asked.append((action, list(items)))
            if self.outcome.kind == "done":
                self.choice = items[0]
            return self.outcome
        dialog = LoginSetupDialog(None, run=run, read_state=lambda: State({LOGIN: item}, "apt", True, self.choice))
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        gui_support.wait_shown(dialog)
        dialog.focus_initial()
        return dialog

    def apply(self, dialog, choice):
        dialog.checks[choice].confirm()
        dialog.install_button.clicked()
        self.assertTrue(gui_support.pump_until(lambda: not dialog.busy))

    def test_abre_na_escolha_que_vale_e_nao_ha_o_que_aplicar(self):
        for choice in (LOGIN_OFF, LOGIN, LOGIN_ON_BUTTON):
            dialog = self.open(choice)
            self.assertEqual(dialog.selected(), choice)
            self.assertIs(dialog.get_focus(), dialog.checks[choice])
            self.assertFalse(dialog.install_button.get_sensitive())
            self.assertFalse(dialog.undo_button.get_visible() or dialog.start_over_button.get_visible())

    def test_cada_escolha_pede_o_seu(self):
        dialog = self.open()
        for choice in (LOGIN_ON_BUTTON, LOGIN, LOGIN_OFF):
            self.apply(dialog, choice)
            self.assertFalse(dialog.install_button.get_sensitive(), "já é a que vale")
        self.assertEqual(self.asked, [("install", [choice]) for choice in (LOGIN_ON_BUTTON, LOGIN, LOGIN_OFF)])

    def test_diz_quando_a_escolha_passa_a_valer(self):
        dialog = self.open()
        self.outcome = Outcome("done", warnings=(system_setup.RESTART_LOGIN,))
        self.apply(dialog, LOGIN)
        self.assertIn("depois de reiniciar", dialog.status_label.get_text())
        self.outcome = Outcome("done")
        self.apply(dialog, LOGIN_ON_BUTTON)
        self.assertIn("próxima vez", dialog.status_label.get_text())

    def test_falha_mantem_a_escolha_e_mostra_o_comando_dela(self):
        dialog = self.open()
        self.outcome = Outcome("failed", (LOGIN,), "sem rede")
        self.apply(dialog, LOGIN_ON_BUTTON)
        self.assertEqual(dialog.selected(), LOGIN_ON_BUTTON)
        self.assertTrue(dialog.install_button.get_sensitive())
        self.assertIn(LOGIN_ON_BUTTON, dialog.command_label.get_text())
        self.assertIn("sem rede", dialog.status_label.get_text())

    def test_senha_cancelada_nao_muda_nada(self):
        dialog = self.open(LOGIN)
        self.outcome = Outcome("cancelled")
        self.apply(dialog, LOGIN_OFF)
        self.assertEqual((self.asked, self.choice), ([("install", [LOGIN_OFF])], LOGIN))
        self.assertTrue(dialog.install_button.get_sensitive(), "dá para tentar de novo")

    def test_instalacao_incompleta_se_aplica_de_novo(self):
        self.assertTrue(self.open(LOGIN, OUTDATED).install_button.get_sensitive())


if __name__ == "__main__":
    unittest.main()
