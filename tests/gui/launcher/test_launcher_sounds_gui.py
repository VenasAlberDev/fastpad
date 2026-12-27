"""Que sons o Launcher pede em cada percurso: um por ação, e silêncio onde nada mudou."""
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from launcher_tabs_support import B, LB, LT, RB, RT, TabsCase  # noqa: E402
from sound_support import record_sounds  # noqa: E402
from system.sounds import PLAYER  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()

APPS = [{"name": name, "command": "/bin/true", "arguments": ""} for name in ("Um", "Dois")]


class LauncherSounds(unittest.TestCase):
    def setUp(self):
        self.heard = record_sounds(self)

    def open(self, from_settings=False, **config):
        dialog = launcher_window.ControllerDialog(
            None, {**sample_config(), "applications": APPS, "confirm_before_launch": True, **config},
            from_settings=from_settings)
        self.addCleanup(lambda: dialog.closed or dialog.close())
        dialog.show()
        gui_support.pump(300)
        return dialog

    def test_abrir_andar_e_sair(self):
        dialog = self.open()
        self.assertEqual(self.heard(), ["launcher_open"])
        for direction, expected in (("left", []), ("right", ["navigate_side"]), ("right", []),
                                    ("up", ["item_up"]), ("up", []), ("right", ["item_side"]), ("right", []),
                                    ("down", ["navigate_down"]), ("down", []),
                                    ("left", ["navigate_side"])):
            dialog.move_toward(direction)
            self.assertEqual(self.heard(), expected, direction)
        dialog.handle_back()
        self.assertTrue(dialog.closed)
        self.assertEqual(self.heard(), ["launcher_close"])

    def test_confirmar_voltar_e_abrir(self):
        dialog = self.open()
        self.heard()
        dialog.activate_picker_selection()
        self.assertTrue(gui_support.pump_until(lambda: dialog.mode == "confirm" and not dialog.view_transitioning))
        self.assertEqual(self.heard(), ["select"])
        dialog.move_toward("right")
        dialog.move_toward("right")
        self.assertEqual(self.heard(), ["item_side"])
        dialog.handle_back()
        self.assertTrue(gui_support.pump_until(lambda: dialog.mode == "picker" and not dialog.view_transitioning))
        self.assertEqual(self.heard(), ["back"])
        with mock.patch.object(launcher_window.app_actions, "launch"):
            dialog.current_app = APPS[0]
            dialog.launch()
        self.assertTrue(dialog.closed)
        self.assertEqual(self.heard(), ["app_open"], "sem o som de fechar o Launcher por cima")

    def test_trazer_um_aplicativo_aberto_para_a_frente(self):
        for found, expected in ((False, ["error"]), (True, ["app_open"])):
            dialog = self.open()
            self.heard()
            with mock.patch.object(launcher_window.app_actions, "bring_to_front", return_value=found):
                dialog.activate_running_app(APPS[0])
                gui_support.wait_app(dialog)
            self.assertEqual((dialog.closed, self.heard()), (found, expected))

    def test_fechar_um_aplicativo_so_soa_quando_ele_saiu(self):
        dialog = self.open()
        dialog.running_app_indices = {0}
        self.heard()
        with mock.patch.object(launcher_window.app_actions, "close", return_value=(True, False)):
            dialog.close_selected_app()
            self.assertEqual(self.heard(), [], "o pedido ainda não é o fechamento")
            self.assertTrue(gui_support.pump_until(lambda: 0 in dialog.closed_flash))
        self.assertEqual(self.heard(), ["app_close"])
        dialog.closing_app_indices.add(1)               # só o fim de um fechamento pedido conta
        dialog.finish_app_close(1, True, True)
        self.assertEqual(self.heard(), ["error"])
        dialog.apply_running_app_states({1})
        dialog.apply_running_app_states(set())
        self.assertEqual(self.heard(), [], "o aplicativo saiu sozinho: nada foi pedido")

    def test_o_que_abre_em_outro_processo_soa_ja_no_aperto(self):
        """A janela leva até um segundo para aparecer, e só então faz o som dela: até lá, o botão parecia mudo."""
        for press in (lambda dialog: dialog.settings_button.clicked(), lambda dialog: dialog.bluetooth_button.clicked(),
                      lambda dialog: dialog.perform("settings"), lambda dialog: dialog.perform("edit-app"),
                      lambda dialog: (setattr(dialog, "focus_target", "bluetooth"), dialog.activate_picker_selection())):
            dialog = self.open()
            self.heard()
            before_start = []
            with mock.patch("system.instance.start", side_effect=lambda *_args: before_start.extend(self.heard())
                            or mock.Mock(poll=lambda: None)) as start:
                press(dialog)
            self.assertTrue(start.called)
            self.assertEqual((before_start, self.heard()), (["press"], []), "um só, e sem esperar o processo")
            dialog.close()

    def test_o_botao_soa_mesmo_com_a_janela_do_bluetooth_ja_aberta(self):
        dialog = self.open()
        with mock.patch("system.instance.start", return_value=mock.Mock(poll=lambda: None)) as start:
            dialog.bluetooth_button.clicked()
            self.heard()
            dialog.bluetooth_button.clicked()
        self.assertEqual((start.call_count, self.heard()), (1, ["press"]), "não abre outra, mas o aperto soa")

    def test_sim_e_nao_soam_como_botoes(self):
        for selection, expected in ((1, ["press"]), (0, ["press", "app_open"])):
            dialog = self.open()
            dialog.activate_picker_selection()
            self.assertTrue(gui_support.pump_until(lambda: dialog.mode == "confirm" and not dialog.view_transitioning))
            dialog.selection = selection
            self.heard()
            with mock.patch.object(launcher_window.app_actions, "launch"):
                dialog.perform("launch" if selection == 0 else "return-to-picker")
            self.assertEqual(self.heard(), expected)
            dialog.close()

    def test_vindo_das_configuracoes_o_som_foi_o_delas(self):
        self.open(from_settings=True)
        self.assertEqual(self.heard(), [])

    def test_a_opcao_da_confirmacao_soa_so_quando_a_pessoa_muda(self):
        dialog = self.open()
        dialog.activate_picker_selection()
        self.assertTrue(gui_support.pump_until(lambda: dialog.mode == "confirm" and not dialog.view_transitioning))
        self.assertEqual(self.heard(), ["launcher_open", "select"], "montar a tela não soa")

    def test_abertura_automatica_tem_um_som_so(self):
        for index, expected in ((0, ["app_open"]), (None, ["launcher_open"])):
            dialog = self.open()
            dialog.device_fingerprint = "pad"
            self.heard()
            with mock.patch.object(launcher_window, "autostart_application_index", return_value=index), \
                    mock.patch("system.processes.is_application_running", return_value=False), \
                    mock.patch.object(launcher_window.app_actions, "launch"):
                dialog.autostart_app_for_connected_device()
                gui_support.wait_app(dialog)
            self.assertEqual(self.heard(), expected)

    def test_a_configuracao_do_usuario_vale_ao_abrir(self):
        self.open(sounds_enabled=False, sounds_volume=30)
        self.assertEqual((PLAYER.enabled, PLAYER.volume), (False, 30))


class TabAndCategorySounds(TabsCase):
    def setUp(self):
        super().setUp()
        self.heard = record_sounds(self)

    def test_trocar_de_aba_soa_e_na_ponta_nao(self):
        dialog = self.make()
        self.heard()
        for code, expected in ((RB, ["tab"]), (RB, ["tab"]), (RB, []), (B, ["back"]), (LB, ["tab"]), (LB, ["tab"]), (LB, [])):
            self.tap(dialog, code)
            self.assertEqual(self.heard(), expected, code)
        dialog.tab_bar.buttons[0].clicked()
        self.assertEqual(self.heard(), ["press"], "já está nela, mas o aperto soa")
        dialog.tab_bar.buttons[2].clicked()
        self.assertEqual((dialog.screen.id, self.heard()), ("quick-menu", ["press"]), "pelo mouse, só o do botão")

    def test_trocar_de_categoria_soa_como_andar_entre_itens(self):
        dialog = self.make(default_application="Solto")
        self.heard()
        for code, expected in ((LT, ["item_side"]), (LT, []), (RT, ["item_side"])):
            self.tap(dialog, code)
            self.assertEqual(self.heard(), expected, code)
        dialog.category_rail.cells[-1].clicked()
        self.assertEqual((dialog.category.name, self.heard()), ("Vazia", ["select"]))
        dialog.move_toward("up")
        dialog.move_toward("down")
        self.assertEqual(self.heard(), ["item_up", "item_down"], "não há aplicativo a que chegar")

    def test_a_pergunta_da_categoria(self):
        dialog = self.make()
        program = types.SimpleNamespace(name="Novo", app={"name": "Novo", "command": "/bin/novo"})
        for answer, expected in ((lambda: dialog.handle_back(), ["back"]),
                                 (lambda: dialog.choice_rail.cells[1].clicked(), ["check_on"])):
            self.heard()
            dialog.ask_category(program)
            self.settled(dialog, "choose-category")
            self.assertEqual(self.heard(), ["select"])
            for direction, sound in (("left", []), ("right", ["item_side"])):
                dialog.move_toward(direction)
                self.assertEqual(self.heard(), sound, direction)
            answer()
            self.assertEqual(self.heard(), expected)
            self.settled(dialog, "picker")


if __name__ == "__main__":
    unittest.main()
