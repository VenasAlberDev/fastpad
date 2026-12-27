"""A aba "Uso do sistema" do Launcher: mostradores, nível de detalhe, lista de programas e fechamento."""
import types
import unittest
from dataclasses import replace
from unittest import mock

import gui_support
from evdev import ecodes

gui_support.bootstrap()

from launcher_tabs_support import A, B, RB, X, Y, TabsCase  # noqa: E402
from system.app_icons import AppIconFinder  # noqa: E402
from system.usage import rules  # noqa: E402
from system.usage.program_rules import ProgramUse  # noqa: E402
from system.window_control import OpenWindow  # noqa: E402
from ui.gtk import Gdk  # noqa: E402
from ui.launcher import usage as usage_module  # noqa: E402
from ui.launcher.usage_view import dials, meters  # noqa: E402
from usage_support import FULL, NUMBERS, FixedUsage, fake_windows  # noqa: E402

START = 315


class UsageCase(TabsCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(usage_module, "UsageSampler", FixedUsage)
        patch.start()
        self.addCleanup(patch.stop)
        FixedUsage.current = FixedUsage.programs = None

    def open_tab(self, **options):
        dialog = self.make(**options)
        self.windows, self.asked = fake_windows(dialog)
        dialog.icon_finder = AppIconFinder(lambda: [("Navegador", "firefox", None), ("Editor", "/usr/bin/xed %U", None)])
        dialog.show_screen(next(each for each in dialog.screens if each.id == "usage"))
        self.assertTrue(gui_support.pump_until(lambda: dialog.usage_view.dials))
        return dialog

    def open_list(self, **options):
        dialog = self.open_tab(**options)
        self.tap(dialog, X)
        self.assertTrue(gui_support.pump_until(lambda: dialog.usage_numbers))
        dialog.usage_opened -= usage_module.CALM_SECONDS
        return dialog

    def rows(self, dialog):
        """[(nome, CPU, GPU, RAM)], de cima para baixo."""
        rows = dialog.usage_view.programs.box.get_children()
        return [(row.name.get_text(), row.percent.get_text(), row.gpu.get_text(), row.memory.get_text()) for row in rows]

    def status(self, dialog, key):
        return dialog.usage_view.programs.rows[key].status.get_text()

    def wait_late(self, dialog, seconds=usage_module.CLOSE_SECONDS):
        """O tempo de espera do fechamento passa sem se esperar de verdade."""
        dialog.usage_closing = {key: (asked - seconds - 1, forced) for key, (asked, forced) in dialog.usage_closing.items()}
        dialog._refresh_usage_programs()


class UsageTab(UsageCase):
    def test_e_a_ultima_aba_e_b_volta_ao_menu_rapido(self):
        dialog = self.make(default_application="Série")
        fake_windows(dialog)
        self.tap(dialog, RB)
        self.tap(dialog, RB)
        self.assertEqual((dialog.mode, dialog.tab_bar.current_title), ("usage", "Uso do sistema"))
        self.tap(dialog, B)
        self.assertEqual((dialog.mode, self.place(dialog)), ("picker", ("Todos", "Série", "apps")))

    def test_nada_nela_abre_edita_ou_fecha_um_cartao(self):
        dialog = self.open_tab()
        dialog.running_app_indices = {dialog.selection}
        with mock.patch.object(dialog, "launch") as launch, mock.patch("ui.launcher.app_editor.instance.start") as start, \
                mock.patch.object(dialog, "set_card_status") as status:
            for code in (Y, START):
                self.tap(dialog, code)
                gui_support.pump(450)                       # START espera pelo atalho global
            self.assertTrue(dialog.usage_listing, "START é como A")
            self.tap(dialog, B)
            dialog.move_toward("up")
            self.assertEqual(dialog.focus_target, "bluetooth")
            for code in (X, Y):
                self.tap(dialog, code)
            for called in (launch, start, status):
                called.assert_not_called()
        dialog.move_toward("down")
        self.assertEqual((dialog.mode, dialog.focus_target), ("usage", "apps"))
        self.assertTrue(dialog.usage_view.menu_button.get_style_context().has_class("selected"))

    def test_so_mede_com_a_aba_a_vista(self):
        dialog = self.make()
        fake_windows(dialog)
        self.assertIsNone(FixedUsage.current)
        for leave in (lambda: self.tap(dialog, B), dialog.close):
            dialog.show_screen(next(each for each in dialog.screens if each.id == "usage"))
            sampler, view = FixedUsage.current, dialog.usage_view
            self.assertEqual((sampler.running, sampler.paused), (True, False))
            gui_support.pump(30)
            leave()
            self.assertTrue(sampler.paused or not sampler.running)
            with mock.patch.object(view, "show_usage") as late:
                sampler.on_usage(FULL)                      # a leitura que já estava a caminho
                gui_support.pump(30)
            late.assert_not_called()

    def test_o_launcher_refeito_na_aba_segue_com_uma_medicao_so(self):
        dialog = self.open_tab()
        before = FixedUsage.current
        dialog.render_picker()
        self.assertTrue(gui_support.pump_until(lambda: dialog.screen.id == "usage" and not dialog.view_transitioning))
        self.assertIs(FixedUsage.current, before)
        self.assertEqual((before.running, before.paused), (True, False))
        self.assertTrue(dialog.usage_view.dials, "com os últimos números, sem esperar outra leitura")

    def test_na_primeira_vez_tudo_aparece_junto_e_ao_voltar_ja_esta_la(self):
        incomplete = replace(FULL, cpu=rules.Cpu(None, 49.0), network=None, disk_flow=None)
        dialog = self.make()
        fake_windows(dialog)
        usage = next(each for each in dialog.screens if each.id == "usage")
        with mock.patch.object(FixedUsage, "usage", incomplete):
            dialog.show_screen(usage)
            gui_support.pump(50)
        self.assertEqual((dialog.usage_view.dials, dialog.usage_view.waiting.get_visible()), ({}, True))
        FixedUsage.current.on_usage(FULL)
        shown = lambda: (dialog.usage_view.dials["cpu"].value.get_text(), list(dialog.usage_view.meters))  # noqa: E731
        self.assertTrue(gui_support.pump_until(lambda: dialog.usage_view.dials))
        self.assertEqual(shown(), ("23%", ["disk0", "network"]))
        dialog.show_screen(dialog.screens[0])
        self.assertTrue(FixedUsage.current.paused)
        dialog.show_screen(usage)
        self.assertEqual((shown(), FixedUsage.current.paused), (("23%", ["disk0", "network"]), False))

    def test_os_numeros_e_as_cores_mudam_no_lugar(self):
        dialog = self.open_tab()
        cpu, gpu = dialog.usage_view.dials["cpu"], dialog.usage_view.dials["gpu"]
        has = lambda widget, name: widget.get_style_context().has_class(name)  # noqa: E731
        self.assertEqual((cpu.value.get_text(), cpu.highlight.get_text()), ("23%", "49 °C"))
        self.assertTrue(has(gpu.arc, "high") and has(gpu.highlight, "warm"))
        FixedUsage.current.on_usage(replace(FULL, cpu=rules.Cpu(97.0, 91.0)))
        self.assertTrue(gui_support.pump_until(lambda: cpu.value.get_text() == "97%"))
        self.assertIs(dialog.usage_view.dials["cpu"], cpu)
        self.assertTrue(has(cpu.arc, "high") and has(cpu.highlight, "hot") and not has(cpu.highlight, "warm"))

    def test_y_mostra_mais_e_dura_enquanto_o_launcher_esta_aberto(self):
        dialog = self.open_tab()
        self.assertEqual(list(dialog.usage_view.meters), ["disk0", "network"])
        self.assertIn("Y: mais detalhes", dialog.hint_label.get_text())
        self.tap(dialog, Y)
        self.assertEqual(list(dialog.usage_view.meters), ["disk0", "disk1", "network", "disk-flow", "swap", "gpu0"])
        self.assertIn("Y: menos detalhes", dialog.hint_label.get_text())
        icons = lambda key: dialog.usage_view.dials[key].heaviest  # noqa: E731
        self.assertTrue(gui_support.pump_until(lambda: icons("cpu")))
        self.assertEqual((icons("cpu"), icons("gpu"), icons("memory")), ([4, 2, 1], [4, 2], [2, 4, 1]))
        self.tap(dialog, B)
        self.assertTrue(FixedUsage.programs.paused, "com outra aba à vista, nada é medido")
        self.tap(dialog, RB)
        self.tap(dialog, RB)
        self.assertEqual(dialog.usage_view.form, "detailed")
        self.tap(dialog, Y)
        self.assertEqual(dialog.usage_view.form, "simple")

    def test_os_icones_aparecem_junto_com_os_detalhes(self):
        dialog = self.open_tab()
        programs, icons = FixedUsage.programs, dialog.usage_view.dials["cpu"].icons
        for _reading in range(usage_module.READY_READINGS):
            programs.on_usage(NUMBERS)
        self.assertTrue(gui_support.pump_until(lambda: programs.paused), "no nível simples, com os números prontos, nada mais é medido")
        for _time in range(2):
            dialog.usage_action("edit")                     # sem esperar nenhuma leitura
            self.assertEqual((len(icons.get_children()), icons.get_visible()), (3, True))
            self.assertEqual((FixedUsage.programs, programs.paused), (programs, False))
            dialog.usage_action("edit")
            self.assertEqual((programs.paused, dialog.usage_source), (True, None))

    def test_ao_voltar_a_aba_com_os_detalhes_os_icones_ja_estao_la(self):
        dialog = self.open_tab()
        self.tap(dialog, Y)
        self.assertTrue(gui_support.pump_until(lambda: dialog.usage_view.dials["cpu"].heaviest))
        programs = FixedUsage.programs
        usage, other = dialog.screen, dialog.screens[0]
        dialog.show_screen(other)
        self.assertEqual((programs.paused, dialog.usage_source), (True, None))
        programs.on_usage({**NUMBERS, "xed": ProgramUse(99.0, 1, {101: 1}, 0.0)})     # a leitura que já estava a caminho
        gui_support.pump(30)
        dialog.show_screen(usage)
        self.assertEqual(dialog.usage_view.dials["cpu"].heaviest, [1, 4, 2], "sem esperar nenhuma leitura")
        self.assertEqual((FixedUsage.programs, programs.paused), (programs, False))
        dialog.render_picker()                              # refeito: os cartões são outros
        self.assertTrue(gui_support.pump_until(lambda: dialog.usage_view.dials and not dialog.view_transitioning))
        self.assertEqual(dialog.usage_view.dials["cpu"].heaviest, [1, 4, 2])

    def test_fechar_o_launcher_em_qualquer_aba_termina_a_medicao(self):
        for away in (False, True):
            dialog = self.open_tab()
            programs, system = FixedUsage.programs, FixedUsage.current
            if away:
                dialog.show_screen(dialog.screens[0])
            self.assertTrue(programs.running)
            dialog.close()
            self.assertEqual((programs.running, system.running, dialog.usage_source), (False, False, None))

    def test_o_programa_que_fechou_no_nivel_simples_nao_volta_nos_detalhes(self):
        dialog = self.open_tab()
        self.assertTrue(gui_support.pump_until(lambda: dialog.usage_numbers))
        self.windows[:] = [window for window in self.windows if window.program != "firefox"]
        dialog.usage_action("edit")
        self.assertEqual(dialog.usage_view.dials["cpu"].heaviest, [4, 1])

    def test_cabe_na_janela_normal_e_na_menor_em_todas_as_formas(self):
        for size in ((900, 550), (640, 400)):
            dialog = self.open_tab(size=size)
            for code, form in ((None, "simple"), (Y, "detailed"), (A, "list")):
                if code:
                    self.tap(dialog, code)
                gui_support.pump(400)
                self.assertEqual(dialog.usage_view.form, form)
                self.assertEqual((dialog.window.get_allocated_width(), dialog.window.get_allocated_height()), size, form)
                labels = [label for dial in dialog.usage_view.dials.values() for label in (dial.value, dial.name, dial.highlight)]
                labels += [dial.detail for dial in dialog.usage_view.dials.values()]
                labels += [label for meter in dialog.usage_view.meters.values() if meter.get_mapped() for label in (meter.name, meter.value)]
                if form == "list":
                    labels += [label for row in dialog.usage_view.programs.rows.values() for label in (row.percent, row.gpu, row.memory)]
                for label in labels:
                    self.assertFalse(label.get_layout().is_ellipsized(), (size, form, label.get_text()))
            dialog.close()


class Programs(UsageCase):
    def test_x_abre_a_lista_do_mais_pesado_para_o_mais_leve_e_b_a_fecha(self):
        dialog = self.open_list()
        self.assertEqual(self.rows(dialog), [("Hades II", "31%", "87%", "1,0 GiB"), ("Navegador", "12%", "8%", "2,2 GiB"),
                                             ("Editor", "1%", "0%", "90,0 MiB")])
        self.assertIn("X: fechar programa", dialog.hint_label.get_text())
        self.assertEqual(dialog.usage_chosen, "steam_app_7", "começa no mais pesado")
        self.tap(dialog, B)
        self.assertEqual((dialog.mode, dialog.usage_listing, dialog.usage_source), ("usage", False, None))
        self.tap(dialog, B)
        self.assertEqual(dialog.mode, "picker")

    def test_x_duas_vezes_seguidas_nao_fecha_um_programa(self):
        dialog = self.open_tab()
        self.tap(dialog, X)
        self.tap(dialog, X)
        self.assertEqual((dialog.usage_listing, self.asked), (True, []))
        dialog.usage_opened -= usage_module.CALM_SECONDS
        self.tap(dialog, X)
        self.assertEqual(self.asked, [4])

    def test_o_x_vermelho_se_alcanca_pela_direita_e_por_cima_e_fecha_a_lista(self):
        for direction in ("up", "right"):
            dialog = self.open_list()
            dialog.move_toward(direction)
            button = dialog.usage_view.programs.close_button
            self.assertTrue(dialog.usage_on_close and button.get_style_context().has_class("selected"))
            self.tap(dialog, X)
            self.assertEqual((self.asked, dialog.usage_listing), ([], True), "no ✕, o botão X não fecha programa")
            dialog.move_toward("down")
            self.assertEqual((dialog.usage_on_close, dialog.usage_chosen), (False, "steam_app_7"))
            dialog.move_toward(direction)
            self.tap(dialog, A)
            self.assertEqual((dialog.usage_listing, dialog.usage_on_close, dialog.mode), (False, False, "usage"))
            dialog.close()

    def test_placa_que_nao_informa_por_programa_fica_sem_a_coluna(self):
        dialog = self.open_list()
        row = dialog.usage_view.programs.rows["xed"]
        self.assertTrue(row.gpu.get_visible())
        FixedUsage.programs.on_usage({key: replace(use, gpu=None) for key, use in NUMBERS.items()})
        self.assertTrue(gui_support.pump_until(lambda: not row.gpu.get_visible()))
        self.assertFalse(dialog.usage_view.programs.heads["gpu"].get_visible())
        self.tap(dialog, Y)
        self.assertEqual(dialog.usage_sorted, "memory")

    def test_a_medicao_sabe_de_que_programa_e_cada_janela(self):
        dialog = self.open_list()
        reader = FixedUsage.programs.reader()
        self.assertEqual(reader._roots(), {101: "xed", 102: "firefox", 103: "firefox", 104: "steam_app_7"})

    def test_y_ordena_por_gpu_e_ram_e_a_selecao_segue_o_programa(self):
        dialog = self.open_list()
        dialog.choose_usage_program("steam_app_7")
        self.tap(dialog, Y)
        self.assertEqual(dialog.usage_sorted, "gpu")
        self.assertIn("Y: ordenar por RAM", dialog.hint_label.get_text())
        self.tap(dialog, Y)
        self.assertEqual([name for name, *_rest in self.rows(dialog)], ["Navegador", "Hades II", "Editor"])
        self.assertEqual(dialog.usage_chosen, "steam_app_7")
        FixedUsage.programs.on_usage({**NUMBERS, "xed": ProgramUse(0.0, 9 * 1024 ** 3, {101: 1})})
        self.assertTrue(gui_support.pump_until(lambda: self.rows(dialog)[0][0] == "Editor"))
        self.assertEqual(dialog.usage_chosen, "steam_app_7")
        self.assertTrue(dialog.usage_view.programs.rows["steam_app_7"].get_style_context().has_class("selected"))

    def test_direcoes_andam_na_lista_e_do_alto_dela_vao_aos_botoes_do_canto(self):
        dialog = self.open_list()
        dialog.choose_usage_program("steam_app_7")
        for direction, chosen in (("down", "firefox"), ("left", "firefox"), ("down", "xed"), ("down", "xed"), ("up", "firefox"),
                                  ("up", "steam_app_7")):
            dialog.move_toward(direction)
            self.assertEqual((dialog.usage_chosen, dialog.focus_target), (chosen, "apps"))
        dialog.move_toward("up")
        self.assertTrue(dialog.usage_on_close)
        dialog.move_toward("up")
        self.assertEqual(dialog.focus_target, "bluetooth")
        self.tap(dialog, X)
        self.assertEqual(self.asked, [], "com a seleção no canto, X não fecha o programa que ficou marcado")

    def test_x_pede_a_todas_as_janelas_do_programa(self):
        dialog = self.open_list()
        dialog.choose_usage_program("firefox")
        self.tap(dialog, X)
        self.tap(dialog, X)
        self.assertEqual((self.asked, self.status(dialog, "firefox")), ([2, 3], "Fechando…"))
        self.windows[:] = [window for window in self.windows if window.program != "firefox"]
        dialog._refresh_usage_programs()
        self.assertEqual(dialog.usage_chosen, "xed", "a seleção fica no que ocupou o lugar")
        self.assertEqual(len(self.rows(dialog)), 2)

    def test_so_o_segundo_x_forca_e_so_depois_do_aviso(self):
        dialog = self.open_list()
        dialog.choose_usage_program("firefox")
        with mock.patch.object(usage_module.processes, "end_processes") as end:
            self.tap(dialog, X)
            self.wait_late(dialog)
            self.assertEqual(self.status(dialog, "firefox"), "Não fechou. X de novo: forçar")
            end.assert_not_called()
            self.tap(dialog, X)
            self.assertTrue(gui_support.pump_until(lambda: end.called))
            end.assert_called_once_with({102: 1, 103: 1})
            self.assertEqual(self.asked, [2, 3])

    def test_o_segundo_x_vai_para_o_mesmo_programa_mesmo_que_outro_passe_a_pesar_mais(self):
        dialog = self.open_list()
        self.tap(dialog, X)
        self.wait_late(dialog)
        FixedUsage.programs.on_usage({**NUMBERS, "xed": ProgramUse(99.0, 1, {101: 1})})
        self.assertTrue(gui_support.pump_until(lambda: self.rows(dialog)[0][0] == "Editor"))
        with mock.patch.object(usage_module.processes, "end_processes") as end:
            self.tap(dialog, X)
            self.assertTrue(gui_support.pump_until(lambda: end.called))
            end.assert_called_once_with({104: 1})

    def test_sem_saber_o_processo_nunca_forca(self):
        dialog = self.open_list()
        FixedUsage.programs.on_usage({})
        self.assertTrue(gui_support.pump_until(lambda: not dialog.usage_numbers))
        dialog.choose_usage_program("xed")
        with mock.patch.object(usage_module.processes, "end_processes") as end:
            self.tap(dialog, X)
            self.wait_late(dialog)
            self.assertEqual((self.status(dialog, "xed"), dialog.usage_view.programs.rows["xed"].percent.get_text()), ("Não fechou", "—"))
            self.tap(dialog, X)
            gui_support.pump(50)
            end.assert_not_called()
        self.assertEqual(self.asked, [1, 1])

    def share_process(self, dialog):
        """As janelas do xed e do Firefox passam a ser do mesmo processo."""
        ask = dialog._ask_windows
        dialog._ask_windows = lambda name, *arguments: 101 if name == "process_of" and arguments[0] in (1, 2, 3) else ask(name, *arguments)
        dialog.usage_pids = {}
        dialog._refresh_usage_programs()

    def test_programas_do_mesmo_processo_mostram_o_uso_dele_e_nunca_sao_forcados(self):
        dialog = self.open_list()
        self.share_process(dialog)
        FixedUsage.programs.on_usage({"xed": ProgramUse(12.0, 1024 ** 3, {101: 1}, 0.0)})
        self.assertTrue(gui_support.pump_until(lambda: self.rows(dialog)[0][1] == "12%"))
        self.assertEqual({row[1:] for row in self.rows(dialog)[:2]}, {("12%", "0%", "1,0 GiB")})
        with mock.patch.object(usage_module.processes, "end_processes") as end:
            for key in ("xed", "firefox"):
                dialog.choose_usage_program(key)
                self.tap(dialog, X)
                self.wait_late(dialog)
                self.assertEqual(self.status(dialog, key), "Não fechou")
                self.tap(dialog, X)
            gui_support.pump(50)
            end.assert_not_called()

    def test_a_selecao_nao_pula_para_quem_passou_a_pesar_mais(self):
        dialog = self.open_list()
        FixedUsage.programs.on_usage({**NUMBERS, "xed": ProgramUse(99.0, 1, {101: 1}, 0.0)})
        self.assertTrue(gui_support.pump_until(lambda: self.rows(dialog)[0][0] == "Editor"))
        self.tap(dialog, X)
        self.assertEqual((dialog.usage_chosen, self.asked), ("steam_app_7", [4]))

    def test_reabrir_a_lista_pede_de_novo_antes_de_forcar(self):
        dialog = self.open_tab()
        self.tap(dialog, Y)                         # com os detalhes, a medição não para ao fechar a lista
        self.tap(dialog, X)
        dialog.usage_opened -= usage_module.CALM_SECONDS
        self.tap(dialog, X)
        self.wait_late(dialog)
        self.assertEqual(dialog.usage_refused, {"steam_app_7"})
        self.tap(dialog, B)
        self.tap(dialog, X)
        dialog.usage_opened -= usage_module.CALM_SECONDS
        with mock.patch.object(usage_module.processes, "end_processes") as end:
            self.tap(dialog, X)
            gui_support.pump(50)
            end.assert_not_called()
        self.assertEqual(self.asked, [4, 4])

    def test_a_leitura_nova_nao_desfaz_a_rolagem_do_mouse(self):
        dialog = self.open_list(size=(640, 400))
        self.windows += [OpenWindow(number, f"programa{number}", "", "", 0) for number in range(10, 25)]
        dialog._refresh_usage_programs()
        gui_support.pump(300)
        scroll = dialog.usage_view.programs.scroller.get_vadjustment()
        scroll.set_value(scroll.get_upper())
        bottom = scroll.get_value()
        self.assertGreater(bottom, 100)
        for percent in (99.0, 0.5):                 # a ordem muda a cada leitura
            FixedUsage.programs.on_usage({**NUMBERS, "programa20": ProgramUse(percent, 1, {120: 1}, 0.0)})
            gui_support.pump(100)
            self.assertEqual(scroll.get_value(), bottom)

    def test_a_janela_que_muda_de_programa_segue_medida(self):
        dialog = self.open_list()
        self.windows[0] = replace(self.windows[0], program="Gedit")
        dialog._refresh_usage_programs()
        self.assertEqual(dialog.usage_roots[101], "gedit")

    def test_toque_rapido_no_analogico_vale_mesmo_ja_solto(self):
        dialog = self.open_list()
        dialog.reader = mock.Mock(axis_values=lambda: {ecodes.ABS_X: 0.1, ecodes.ABS_Y: 0.0})
        dialog.window_has_focus = True          # o Xvfb o tira quando quer
        dialog.process_event(types.SimpleNamespace(type=ecodes.EV_ABS, code=ecodes.ABS_Y, value=255, path="", transition=1, normalized=1.0))
        gui_support.pump(30)
        self.assertEqual(dialog.usage_chosen, "firefox")

    def test_sem_programas_diz_isso(self):
        dialog = self.open_list()
        self.windows.clear()
        dialog._refresh_usage_programs()
        self.assertTrue(dialog.usage_view.programs.empty.get_visible())
        self.tap(dialog, X)
        dialog.move_toward("down")
        self.assertIsNone(dialog.usage_chosen)

    def test_pelo_teclado_e_pelo_mouse(self):
        dialog = self.open_tab(mode="keyboard")
        dialog.usage_view.menu_button.clicked()
        self.assertTrue(dialog.usage_listing)
        dialog.usage_view.programs.rows["xed"].clicked()
        self.assertEqual(dialog.usage_chosen, "xed")
        dialog.usage_opened -= usage_module.CALM_SECONDS
        event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        event.keyval = Gdk.KEY_x
        dialog.on_key(None, event)
        self.assertEqual(self.asked, [1])
        dialog.usage_view.programs.close_button.clicked()
        self.assertFalse(dialog.usage_listing)


class Content(unittest.TestCase):
    def test_textos_em_portugues(self):
        shown = {key: (highlight, detail) for key, _name, _percent, _about, highlight, _heat, detail in dials(FULL)}
        self.assertEqual(shown, {"cpu": ("49 °C", "3,4 GHz"), "gpu": ("78 °C", "3,0 de 4,0 GiB"),
                                 "memory": ("4,2 GiB", "de 15,4 GiB")})
        texts = {key: value for key, _name, value, _percent in meters(FULL, detailed=True)}
        self.assertEqual(texts, {"disk0": "156 GiB livres", "disk1": "300 GiB livres", "disk-flow": "3,1 MiB/s · 289 KiB/s",
                                 "network": "↓ 1,5 MiB/s  ↑ 3,8 KiB/s", "swap": "102 MiB", "gpu0": "≈ 12%"})

    def test_sem_dado_o_mostrador_nao_aparece_e_o_numero_que_falta_nao_e_zero(self):
        self.assertEqual((dials(rules.Usage()), meters(rules.Usage(), True)), ([], []))
        usage = rules.Usage(cpu=rules.Cpu(None, 50.0), gpus=(rules.Gpu("NVIDIA", asleep=True),))
        self.assertEqual([(key, percent, highlight) for key, _name, percent, _about, highlight, *_rest in dials(usage)],
                         [("cpu", None, "50 °C"), ("gpu", None, "Em repouso")])

    def test_so_com_a_integrada_e_ela_que_aparece(self):
        intel = rules.Gpu("Intel", 12.0, approximate=True)
        self.assertIs(rules.main_gpu((intel,)), intel)
        self.assertIs(rules.main_gpu(FULL.gpus), FULL.gpus[1])
        self.assertIsNone(rules.main_gpu(()))


if __name__ == "__main__":
    unittest.main()
