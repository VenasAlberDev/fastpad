"""Procurar um aplicativo aberto não para o Launcher: a procura roda fora da thread da interface."""
import threading
import unittest
from unittest import mock

import gui_support

gui_support.bootstrap()

from launcher_tabs_support import APPS, TabsCase  # noqa: E402
from launcher import app_actions  # noqa: E402
from system import processes  # noqa: E402


class SlowLookup(TabsCase):
    """`is_application_running` e `bring_to_front` só respondem quando o teste deixa."""

    def setUp(self):
        super().setUp()
        self.release, self.asked, self.fronted, self.launched, self.wanted = threading.Event(), [], [], [], []
        self.is_open, self.comes = False, True
        self.addCleanup(self.release.set)

        def lookup(app):
            self.asked.append(app["name"])
            self.release.wait(10)
            return self.is_open

        def front(app, wanted=lambda: True, **_options):
            self.fronted.append(app["name"])
            self.release.wait(10)
            self.wanted.append(wanted())
            return self.wanted[-1] and self.comes
        for owner, name, value in ((processes, "is_application_running", lookup), (app_actions, "bring_to_front", front),
                                   (app_actions, "launch", lambda app: self.launched.append(app["name"]))):
            patch = mock.patch.object(owner, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def ask(self, dialog, app=0):
        dialog.open_or_activate(dialog.apps[app], dialog.launch)
        self.assertTrue(gui_support.pump_until(lambda: self.asked))

    def answer(self, dialog):
        self.release.set()
        gui_support.wait_app(dialog)

    def test_a_tela_segue_respondendo_durante_a_procura(self):
        dialog = self.make()
        self.ask(dialog)
        before = dialog.selection
        dialog.move_toward("right")
        self.assertNotEqual(dialog.selection, before)
        self.assertEqual((self.launched, dialog.closed), ([], False))
        self.answer(dialog)
        self.assertEqual((self.launched, dialog.closed), ([APPS[0]["name"]], True), "abre o pedido, não o selecionado")

    def test_aberto_vem_para_a_frente_sem_parar_a_tela(self):
        self.is_open = True
        dialog = self.make()
        self.ask(dialog)
        self.answer(dialog)
        self.assertEqual((self.fronted, self.launched, dialog.closed), ([APPS[0]["name"]], [], True))

    def test_ainda_abrindo_sai_da_frente_e_espera_a_janela(self):
        self.is_open, self.comes = True, None
        dialog = self.make()
        self.ask(dialog)
        self.answer(dialog)
        self.assertEqual((self.launched, dialog.closed), ([], True))

    def test_fechado_antes_da_resposta_nao_abre_nada(self):
        dialog = self.make()
        self.ask(dialog)
        dialog.close()
        self.answer(dialog)
        self.assertEqual(self.launched, [])

    def test_quem_foi_para_outra_tela_nao_ve_o_aplicativo_abrir(self):
        dialog = self.make()
        self.ask(dialog)
        dialog.change_tab(1)
        self.answer(dialog)
        self.assertEqual((self.launched, dialog.closed), ([], False))

    def test_o_mesmo_pedido_repetido_abre_uma_vez_e_outro_o_substitui(self):
        dialog = self.make()
        self.ask(dialog)
        dialog.open_or_activate(dialog.apps[0], dialog.launch)
        gui_support.pump(50)
        self.assertEqual(self.asked, [APPS[0]["name"]])
        dialog.open_or_activate(dialog.apps[1], dialog.launch)
        self.answer(dialog)
        self.assertEqual(self.launched, [APPS[1]["name"]])

    def test_o_launcher_nao_toma_o_foco_do_aplicativo_que_vem(self):
        """Início automático: ele começa enquanto o Launcher ainda insiste em pegar o foco."""
        self.comes = False
        dialog = self.make()
        dialog.window.is_active = lambda: False
        dialog.start_focus_acquisition()
        with mock.patch.object(dialog, "request_focus") as request:
            dialog.activate_running_app(dialog.apps[0])
            dialog.activate_running_app(dialog.apps[0])
            gui_support.pump(500)                   # mais que as duas primeiras verificações de foco
            request.assert_not_called()
            self.answer(dialog)
            self.assertFalse(dialog.closed)
            request.assert_called()                 # ele não veio: o Launcher volta a pedir o foco
        self.assertEqual(self.fronted, [APPS[0]["name"]])

    def bring(self, dialog, app=0):
        dialog.activate_running_app(dialog.apps[app])
        self.assertTrue(gui_support.pump_until(lambda: self.fronted))

    def fronts_answered(self, count=1):
        self.release.set()
        self.assertTrue(gui_support.pump_until(lambda: len(self.wanted) == count))
        gui_support.pump(50)                    # a resposta chega à thread da interface

    def test_quem_foi_para_outra_tela_nao_ve_o_aplicativo_vir(self):
        dialog = self.make()
        self.bring(dialog)
        dialog.change_tab(1)
        self.fronts_answered()
        self.assertEqual((self.wanted, dialog.closed), ([False], False))

    def test_fechar_o_launcher_cancela_o_aplicativo_que_vinha(self):
        dialog = self.make()
        self.bring(dialog)
        dialog.close()
        self.fronts_answered()
        self.assertEqual(self.wanted, [False])

    def test_escolher_outro_cancela_o_que_vinha(self):
        dialog = self.make()
        self.bring(dialog)
        dialog.choose_app(1)
        self.fronts_answered()
        self.assertEqual((self.wanted, self.launched, dialog.closed), ([False], [], False))
        self.assertTrue(gui_support.pump_until(lambda: dialog.mode == "confirm"))

    def test_o_inicio_automatico_da_lugar_ao_aplicativo_escolhido(self):
        dialog = self.make()
        dialog.open_or_activate(dialog.apps[0], dialog.launch, anywhere=True)
        self.assertTrue(gui_support.pump_until(lambda: self.asked))
        dialog.running_app_indices = {1}
        dialog.choose_app(1)
        self.answer(dialog)
        self.assertEqual((self.fronted, self.launched, dialog.closed), ([APPS[1]["name"]], [], True))

    def test_o_inicio_automatico_segue_em_outra_aba(self):
        dialog = self.make(any_controller=True)
        dialog.device_fingerprint = "controle"
        dialog.apps[0] = {**dialog.apps[0], "autostart_on_connect": True, "autostart_devices": []}
        with mock.patch("ui.launcher.window.autostart_application_index", return_value=0):
            dialog.autostart_app_for_connected_device()
        self.assertTrue(gui_support.pump_until(lambda: self.asked))
        dialog.change_tab(1)
        self.answer(dialog)
        self.assertEqual((self.launched, dialog.closed), ([APPS[0]["name"]], True))

    def test_o_editor_aberto_cancela_o_que_se_procurava(self):
        dialog = self.make()
        self.ask(dialog)
        process = mock.Mock(returncode=0, **{"poll.return_value": None})
        with mock.patch("ui.launcher.app_editor.instance.start", return_value=process):
            dialog.open_over_launcher(["editor"])
        self.release.set()
        gui_support.pump(200)
        self.assertEqual((self.launched, dialog.closed), ([], False))
        dialog.close()

    def test_o_sim_abre_o_aplicativo_que_a_pergunta_mostra(self):
        dialog = self.make()
        dialog.choose_app(0)
        self.assertTrue(gui_support.pump_until(lambda: dialog.mode == "confirm"))
        dialog.open_app_by_shortcut(1)
        self.assertTrue(gui_support.pump_until(lambda: self.asked))
        dialog.launch()                         # o SIM, antes da resposta
        self.release.set()
        gui_support.pump(100)
        self.assertEqual(self.launched, [APPS[0]["name"]])

    def test_o_editor_aberto_nao_perde_o_launcher_quando_o_aplicativo_ja_vinha(self):
        """A janela já tinha sido trazida quando o editor abriu: o pedido foi cancelado, não é uma troca de tela."""
        dialog = self.make()
        with mock.patch.object(app_actions, "bring_to_front", self.already_there):
            self.bring(dialog)
            process = mock.Mock(returncode=0, **{"poll.return_value": None})
            with mock.patch("ui.launcher.app_editor.instance.start", return_value=process):
                dialog.open_over_launcher(["editor"])
            self.release.set()
            gui_support.pump(200)
        self.assertEqual((dialog.closed, dialog.app_editor_active), (False, True))
        dialog.close()

    def test_a_pergunta_de_outro_aplicativo_nao_se_fecha_com_o_que_ja_vinha(self):
        dialog = self.make()
        with mock.patch.object(app_actions, "bring_to_front", self.already_there):
            self.bring(dialog)
            dialog.choose_app(1)
            self.release.set()
            gui_support.pump(200)
        self.assertFalse(dialog.closed)
        self.settled(dialog, "confirm")

    def test_o_que_ja_veio_fecha_o_launcher_mesmo_com_troca_de_tela(self):
        dialog = self.make()
        with mock.patch.object(app_actions, "bring_to_front", self.already_there):
            self.bring(dialog)
            dialog.change_tab(1)
            self.release.set()
            self.assertTrue(gui_support.pump_until(lambda: dialog.closed))

    def already_there(self, app, **_options):
        self.fronted.append(app["name"])
        self.release.wait(10)
        return True

    def test_fechado_na_aba_janelas_nao_consta_aberto_ao_voltar(self):
        """Até a primeira leitura depois da volta, o que se sabia é de antes: A procura de novo."""
        self.running = {0}
        dialog = self.make()
        self.assertTrue(gui_support.pump_until(lambda: dialog.running_app_indices == {0}))
        dialog.change_tab(-1)
        late = threading.Event()
        self.addCleanup(late.set)
        self.running = set()
        with mock.patch.object(app_actions, "running_indices", lambda _apps: late.wait(10) and set()):
            dialog.change_tab(1)
            dialog.choose_app(0)
            self.release.set()
            self.settled(dialog, "confirm")
            self.assertEqual((self.fronted, self.asked, dialog.current_app["name"]), ([], ["Um"], "Um"))
            late.set()

    def test_leitura_comecada_antes_de_sair_nao_vale_na_volta(self):
        self.running = {0}
        dialog = self.make()
        self.assertTrue(gui_support.pump_until(lambda: dialog.running_app_indices == {0}))
        self.assertTrue(gui_support.pump_until(lambda: not dialog.running_check_in_flight))
        old, new, reads = threading.Event(), threading.Event(), []
        self.addCleanup(new.set)
        self.addCleanup(old.set)

        def read(_apps):
            reads.append(1)
            if len(reads) == 1:
                old.wait(10)
                return {0}
            new.wait(10)
            return set()
        self.release.set()
        with mock.patch.object(app_actions, "running_indices", read):
            dialog.refresh_running_apps()
            self.assertTrue(gui_support.pump_until(lambda: reads))
            dialog.change_tab(-1)
            dialog.change_tab(1)
            old.set()
            gui_support.pump(100)
            dialog.choose_app(0)
            self.settled(dialog, "confirm")
            self.assertEqual((self.fronted, self.asked), ([], ["Um"]))
            new.set()

    def test_atalho_proprio_durante_a_troca_de_tela_vale_na_tela_nova(self):
        """A troca, que já vinha, não é a pessoa desistindo: o pedido vale, por mais que a procura demore."""
        for is_open in (False, True):
            with self.subTest(is_open=is_open):
                self.is_open = is_open
                for seen in (self.launched, self.fronted, self.asked):
                    seen.clear()
                self.release.clear()
                dialog = self.make()
                dialog.current_app = dialog.apps[0]
                dialog.render_confirmation()
                self.settled(dialog, "confirm")
                dialog.back_to_picker()
                self.assertTrue(dialog.view_transitioning)
                dialog.open_app_by_shortcut(1)
                self.settled(dialog, "picker")
                self.release.set()
                self.assertTrue(gui_support.pump_until(lambda: dialog.closed))
                self.assertEqual((self.launched, self.fronted), ([], ["Filme"]) if is_open else (["Filme"], []))


if __name__ == "__main__":
    unittest.main()
