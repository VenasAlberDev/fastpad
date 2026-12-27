"""As telas na aba Tela e som do Launcher, só com as direções e os botões: escolher, aplicar, manter e voltar. As telas são de mentira."""
import unittest
from dataclasses import replace
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
import paths  # noqa: E402
from config_support import sample_config  # noqa: E402
from display_support import FakeDisplayService, laptop, laptop_only, place, state, tv  # noqa: E402
from system.displays import guard, muffin  # noqa: E402
from system.displays.autorandr import Profile  # noqa: E402
from system.displays.service import LID_CLOSED  # noqa: E402
from system.displays.tv_automation import AWAY, MUTE, SHOWS, TvView  # noqa: E402
from ui.launcher.levels_view import BARS  # noqa: E402
from ui.launcher import levels, screens, window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
LAPTOP, TV = "eDP-1-1", "HDMI-0"


class ScreensTab(unittest.TestCase):
    def setUp(self):
        memory = mock.patch.dict(levels.LAST_SEEN, clear=True)          # o que outra abertura deixou
        memory.start()
        self.addCleanup(memory.stop)

    def open(self, displays, profiles=(), size=(900, 550)):
        self.service = FakeDisplayService(displays, list(profiles) if profiles is not None else None)
        for target, name, value in ((levels.brightness, "read", lambda: 80), (levels.sound, "read", lambda: None),
                                    (screens, "DisplayService", lambda _call_soon: self.service),
                                    (launcher_window, "launcher_window_size", lambda *_screen: size),
                                    (launcher_window.ControllerDialog, "start_gamepads", lambda dialog: None)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.dialog = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="gamepad")
        self.dialog.show()
        self.addCleanup(lambda: self.dialog.closed or self.dialog.close())
        gui_support.wait_shown(self.dialog.window)
        self.show_tab("levels")
        self.assertTrue(gui_support.pump_until(lambda: self.dialog.levels.get("brightness") == 80, 3000))
        return self.dialog

    def show_tab(self, name):
        self.dialog.show_screen(next(each for each in self.dialog.screens if each.id == name))

    def go_to(self, item):
        """Anda com o controle até a linha."""
        while item not in BARS and self.dialog.level_selected() in BARS:
            self.dialog.move_toward("right")
        if item in BARS:
            self.dialog.level_chosen = item             # o caminho até as barras: test_levels_screen_gui.py
            self.dialog._mark_level()
        order = self.dialog.levels_view.usable()
        steps = order.index(item) - order.index(self.dialog.level_selected())
        for _step in range(abs(steps)):
            self.dialog.move_toward("down" if steps > 0 else "up")
        self.assertEqual(self.dialog.level_selected(), item)

    def change(self, item, *directions):
        self.go_to(item)
        for direction in directions:
            self.dialog.move_toward(direction)

    def value(self, item):
        return self.dialog.levels_view.rows[item].value_label.get_text()

    def mode(self):
        return [button.get_tooltip_text() for button in self.dialog.levels_view.mode_buttons.values()
                if button.get_style_context().has_class("current")]

    def in_use(self):
        return [button.get_tooltip_text() for button in self.dialog.levels_view.mode_buttons.values()
                if button.get_style_context().has_class("in-use")]

    def status(self):
        return self.dialog.levels_view.status_label.get_text()

    def apply(self):
        self.go_to("apply")
        self.dialog.perform("open-selected")
        return self.service.trials[-1] if self.service.trials else None

    def wait_for(self, mode):
        self.assertTrue(gui_support.pump_until(lambda: self.dialog.mode == mode and not self.dialog.view_transitioning), self.dialog.mode)

    def applied(self):
        """Aplica, e as telas mudam: fica a pergunta."""
        trial = self.apply()
        trial.on_event(guard.APPLIED, "")
        self.wait_for("question")
        return trial

    # --- escolher
    def test_uma_tela_so_mostra_o_que_ela_aceita(self):
        dialog = self.open(laptop_only())
        self.assertEqual(dialog.levels_view.usable(), ["brightness", "size", "rate", "scale", "apply", "reset"])
        self.assertEqual([self.value(item) for item in ("size", "rate", "scale")], ["1920 × 1080", "144 Hz", "100%"])
        self.change("size", "left")
        self.assertEqual((self.value("size"), self.value("scale")), ("1280 × 720", "100%"))
        self.change("size", "right", "right", "right")
        self.assertEqual(self.value("size"), "1920 × 1080", "para na ponta da lista")
        self.assertIsNone(self.apply(), "nada mudou, nada a aplicar")

    def test_na_maior_taxa_so_ha_seta_para_a_esquerda_e_ela_diminui(self):
        dialog = self.open(laptop_only())
        arrows = dialog.levels_view.rows["rate"].arrows
        self.assertEqual((self.value("rate"), [each.get_sensitive() for each in arrows]), ("144 Hz", [True, False]))
        self.change("rate", "left")
        self.assertEqual((self.value("rate"), [each.get_sensitive() for each in arrows]), ("60.02 Hz", [False, True]))

    def test_os_modos_ficam_lado_a_lado_e_esquerda_e_direita_passam_por_eles(self):
        self.open(laptop_only(tv()))
        self.assertEqual(self.mode(), ["Tela Embutida"])
        seen = []
        for _step in range(4):
            self.change("modes", "right")
            seen += self.mode()
        self.assertEqual(seen, ["Segunda Tela", "Estender", "Duplicar", "Duplicar"])

    def test_o_modo_em_uso_continua_marcado_enquanto_se_escolhe_outro(self):
        dialog = self.open(laptop_only(tv()))
        self.assertEqual((self.in_use(), self.mode()), (["Tela Embutida"], ["Tela Embutida"]))
        self.change("modes", "right", "right")
        self.assertEqual((self.in_use(), self.mode()), (["Tela Embutida"], ["Estender"]))
        self.applied()
        dialog.move_toward("right")
        dialog.perform("answer")
        self.wait_for("levels")
        self.assertEqual((self.in_use(), self.mode()), (["Estender"], ["Estender"]))

    def test_estendidas_cada_tela_tem_a_sua_linha_de_escala(self):
        dialog = self.open(laptop_only(tv(), same_scale=False, layout_mode=3))
        self.change("modes", "right", "right")
        self.assertEqual(dialog.levels_view.usable()[1:], ["modes", "monitor", "primary", "size", "rate", f"scale:{LAPTOP}", f"scale:{TV}", "apply", "reset"])
        self.assertEqual([dialog.levels_view.rows[f"scale:{each}"].name_label.get_text() for each in (LAPTOP, TV)],
                         ["Escala: Built-in", "Escala: LG TV"])
        self.assertEqual(self.value(f"scale:{TV}"), "100%", "começa em 100%, e não na que o Cinnamon sugere")
        self.change(f"scale:{TV}", "right", "right")
        self.assertEqual([self.value(f"scale:{each}") for each in (LAPTOP, TV)], ["100%", "300%"])
        self.assertEqual(self.value("monitor"), "Built-in", "sem trocar a tela que se ajusta")
        self.assertEqual([(each.connectors[0], each.scale) for each in self.apply().layout], [(LAPTOP, 1.0), (TV, 3.0)])

    def test_com_uma_escala_so_para_todas_ou_duplicadas_ha_uma_linha(self):
        for same_scale, steps in ((True, 2), (False, 3), (False, 1)):
            with self.subTest(same_scale=same_scale, steps=steps):
                dialog = self.open(laptop_only(tv(), same_scale=same_scale))
                self.change("modes", *["right"] * 2)
                self.change("modes", *(["left"] if steps == 1 else ["right"] * (steps - 2)))
                self.assertEqual([item for item in dialog.levels_view.usable() if item.startswith("scale")], ["scale"])
                dialog.close()

    def test_as_barras_nao_empurram_as_opcoes(self):
        for size in ((900, 550), (640, 400)):
            with self.subTest(size=size):
                dialog = self.open(laptop_only(tv()), size=size)
                window, row = dialog.window, dialog.levels_view.rows["apply"]
                self.assertEqual(window.get_allocated_width(), size[0])
                left = row.translate_coordinates(window, 0, 0)[0]
                right = window.get_allocated_width() - left - row.get_allocated_width()
                self.assertLessEqual(abs(left - right), 1)
                bar = dialog.levels_view.rows["brightness"]
                start = bar.translate_coordinates(window, 0, 0)[0]
                self.assertTrue(0 <= start and start + bar.get_allocated_width() <= left, start)
                dialog.close()

    def test_com_uma_tela_so_os_modos_aparecem_desativados_e_o_controle_passa_por_cima(self):
        dialog = self.open(laptop_only())
        view = dialog.levels_view
        self.assertTrue(view.rows["modes"].get_mapped())
        self.assertEqual([(text.get_tooltip_text(), text.get_sensitive()) for text in view.mode_buttons.values()],
                         [("Tela Embutida", False), ("Segunda Tela", False), ("Estender", False), ("Duplicar", False)])
        self.assertEqual(self.in_use(), ["Tela Embutida"])
        self.assertNotIn("modes", view.usable())
        self.go_to("size")
        dialog.move_toward("up")
        self.assertNotEqual(dialog.level_selected(), "modes")
        self.service.state = laptop_only(tv())
        self.service.refresh()
        self.assertTrue(all(button.get_sensitive() for button in view.mode_buttons.values()))
        self.assertIn("modes", view.usable())

    def test_o_nome_do_modo_fica_logo_abaixo_do_desenho(self):
        for size in ((900, 550), (640, 400)):
            with self.subTest(size=size):
                dialog = self.open(laptop_only(tv()), size=size)
                for button in dialog.levels_view.mode_buttons.values():
                    image, name = button.get_child().get_children()
                    drawn = image.get_pixel_size() * 34 / 66            # o desenho é largo e baixo
                    top = image.translate_coordinates(button, 0, 0)[1]
                    gap = name.translate_coordinates(button, 0, 0)[1] - top - drawn
                    self.assertTrue(-1 <= gap <= 8, gap)
                dialog.close()

    def test_so_a_tv_e_o_que_se_pede(self):
        self.open(laptop_only(tv()))
        self.change("modes", "right")
        self.change("scale", "right")
        self.assertEqual(self.apply().layout, (place(TV, "3840x2160@60.0", scale=3.0),))

    def test_estender_com_a_tv_de_principal(self):
        dialog = self.open(laptop_only(tv()))
        self.change("modes", "right", "right")
        self.assertEqual((self.value("monitor"), self.value("primary")), ("Built-in", "Sim"))
        self.change("primary", "right")
        self.assertIn("principal", self.status())
        self.change("monitor", "right")
        self.assertEqual((self.value("monitor"), self.value("primary")), ("LG TV", "Não"))
        self.go_to("primary")
        dialog.perform("open-selected")
        self.assertEqual(self.value("primary"), "Sim")
        self.assertEqual([(each.connectors[0], each.primary) for each in self.apply().layout], [(LAPTOP, False), (TV, True)])

    def test_o_mouse_faz_o_mesmo(self):
        dialog = self.open(laptop_only(tv()))
        list(dialog.levels_view.mode_buttons.values())[1].confirm()
        self.assertEqual((self.mode(), dialog.level_selected()), (["Segunda Tela"], "modes"))
        dialog.levels_view.rows["rate"].arrows[0].confirm()
        self.assertEqual((self.value("rate"), dialog.level_selected()), ("30 Hz", "rate"))
        dialog.levels_view.rows["apply"].confirm()
        self.assertEqual(self.service.trials[-1].layout[0].outputs, ((TV, "3840x2160@30.0"),))

    def test_a_linha_escolhida_fica_a_vista_mesmo_na_janela_pequena(self):
        dialog = self.open(laptop_only(tv()), size=(640, 400))
        self.change("modes", "right", "right")
        for item in ("apply", "modes"):
            self.go_to(item)
            gui_support.pump(100)
            place, shown = dialog.levels_view.rows[item].get_allocation(), dialog.levels_view._scroller.get_vadjustment()
            self.assertTrue(shown.get_value() <= place.y and place.y + place.height <= shown.get_value() + shown.get_page_size(),
                            (item, place.y, shown.get_value()))
        self.assertEqual(tuple(dialog.window.get_size()), (640, 400), "a aba rola, não aumenta a janela")

    def test_um_nome_comprido_nao_alarga_as_linhas(self):
        widths = []
        for name in ("LG TV", "Um monitor de nome muito comprido, com a marca e as polegadas"):
            dialog = self.open(laptop_only(replace(tv(), name=name)))
            gui_support.pump(100)
            widths.append(dialog.levels_view.rows["modes"].get_allocated_width())
            dialog.close()
        self.assertEqual(widths[0], widths[1])

    def test_fora_do_cinnamon_so_ficam_o_brilho_e_o_som(self):
        self.assertEqual(self.open(None).levels_view.usable(), ["brightness"])

    def test_ligar_a_tv_faz_aparecerem_os_modos(self):
        dialog = self.open(laptop_only())
        self.go_to("rate")
        self.service.state = laptop_only(tv())
        self.service.refresh()
        self.assertIn("modes", dialog.levels_view.usable())
        self.assertEqual(dialog.level_selected(), "rate", "a seleção não anda sozinha")

    # --- manter ou voltar
    def test_a_pergunta_comeca_em_voltar_conta_o_tempo_e_e_na_propria_janela(self):
        dialog = self.open(laptop_only())
        self.change("rate", "left")
        self.applied()
        self.assertEqual([button.get_label() for button in dialog.question_buttons], ["Voltar", "Manter"])
        self.assertTrue(dialog.question_buttons[0].get_style_context().has_class("selected"))
        self.assertIn("15 s", dialog.question_detail.get_text())
        self.assertTrue(gui_support.pump_until(lambda: "14 s" in dialog.question_detail.get_text(), 2500))

    def test_manter_guarda_no_perfil_e_volta_a_mesma_aba(self):
        dialog = self.open(laptop_only())
        self.change("rate", "left")
        trial = self.applied()
        dialog.move_toward("right")
        dialog.perform("answer")
        self.wait_for("levels")
        self.assertEqual((trial.asked, self.service.saved), (["keep"], ["fastpad-notebook"]))
        self.assertEqual((self.value("rate"), dialog.level_selected()), ("60.02 Hz", "apply"))
        self.assertEqual(self.status(), "")

    def test_guarda_mesmo_com_um_perfil_da_pessoa_a_nao_ser_que_seja_igual(self):
        for current, saved in ((False, ["fastpad-notebook"]), (True, [])):
            with self.subTest(igual=current):
                self.keep_with(Profile("tvpai", True, current), saved)

    def keep_with(self, profile, saved):
        dialog = self.open(laptop_only(), profiles=[profile])
        self.change("rate", "left")
        self.applied()
        dialog.move_toward("right")
        dialog.perform("answer")
        self.wait_for("levels")
        self.assertEqual(self.service.saved, saved)
        self.assertEqual(self.status(), "")
        dialog.close()

    # --- a TV apagada, e redefinir
    def tv_says(self, answer):
        view = answer and TvView(tv().identity, answer)
        patch = mock.patch.object(screens, "published", lambda: view)
        patch.start()
        self.addCleanup(patch.stop)

    def asleep(self):
        return [button.get_tooltip_text() for button in self.dialog.levels_view.mode_buttons.values()
                if button.get_style_context().has_class("asleep") and button.get_sensitive()]

    def test_com_a_tv_apagada_os_modos_dela_ficam_apagados_e_aplicar_a_liga(self):
        self.tv_says(AWAY)
        dialog = self.open(laptop_only(tv()))
        self.assertEqual((self.asleep(), self.status()), (["Segunda Tela", "Estender", "Duplicar"], ""))
        self.change("modes", "right", "right")
        self.assertEqual(self.status(), "", "os modos apagados já o dizem")
        with mock.patch.object(dialog.tv_trial, "start", return_value=False) as turned_on:
            self.assertEqual(len(self.apply().layout), 2)
        turned_on.assert_called_once()
        self.tv_says(SHOWS)
        self.assertTrue(gui_support.pump_until(lambda: not self.asleep(), 4000))

    def test_a_tv_calada_so_conta_como_apagada_se_a_saida_dela_esta_apagada(self):
        self.tv_says(MUTE)
        self.open(laptop_only(tv()))
        self.assertTrue(self.asleep())
        self.dialog.close()
        self.open(state(laptop(), tv("3840x2160@60.0"), layout=[
            place(LAPTOP, "1920x1080@144.0"), place(TV, "3840x2160@60.0", x=1920, primary=False)]))
        self.assertEqual(self.asleep(), [])

    def test_telas_provisorias_podem_ser_escolhidas_como_estao(self):
        self.tv_says(AWAY)
        mark = guard.hold(paths.display_waiting_path())
        self.addCleanup(mark.close)
        self.open(laptop_only(tv()))
        self.assertIsNone(self.apply(), "nada muda nas telas, e nada se pergunta")
        self.assertTrue(guard.waiting_cancelled(), "a TV ligada não traz mais o que esperava")
        self.assertEqual((self.service.saved, self.asleep()[:1]), (["fastpad-lg-tv-notebook"], ["Segunda Tela"]))

    def reset(self, *answer):
        self.go_to("reset")
        self.dialog.perform("open-selected")
        self.wait_for("question")
        for intent in answer:
            self.dialog.move_toward(intent) if intent == "right" else self.dialog.perform(intent)
        self.wait_for("levels")

    def test_redefinir_pergunta_antes_e_comeca_em_cancelar(self):
        dialog = self.open(laptop_only(tv()))
        self.reset("answer")
        self.assertEqual(self.service.resets, 0)
        self.reset("right", "answer")
        self.assertEqual((self.service.resets, dialog.level_selected(), self.status()), (1, "reset", ""))

    def test_o_motivo_de_nao_redefinir_aparece(self):
        self.open(laptop_only(tv()))
        self.service.error = LID_CLOSED
        self.reset("right", "answer")
        self.assertIn("tampa", self.status())

    def test_b_ou_confirmar_sem_escolher_volta_ao_que_era(self):
        for intent in ("back", "answer"):
            with self.subTest(intent=intent):
                dialog = self.open(laptop_only())
                self.change("rate", "left")
                trial = self.applied()
                dialog.perform(intent)
                self.wait_for("levels")
                self.assertEqual((trial.asked, dialog.screen.id, dialog.closed), (["revert"], "levels", False))
                self.assertIn("voltaram", self.status())
                dialog.close()

    def test_sem_resposta_as_telas_voltam_e_a_pergunta_sai(self):
        self.open(laptop_only())
        self.change("rate", "left")
        trial = self.applied()
        trial.on_event(guard.REVERTED, "")
        self.wait_for("levels")
        self.assertEqual(trial.asked, [])
        self.assertIn("voltaram", self.status())

    def test_fechar_o_launcher_sem_responder_desfaz(self):
        for before_the_question in (True, False):
            with self.subTest(before_the_question=before_the_question):
                dialog = self.open(laptop_only())
                self.change("rate", "left")
                trial = self.apply() if before_the_question else self.applied()
                dialog.close()
                self.assertEqual(trial.asked, ["revert"])
                self.assertTrue(self.service.closed)

    def test_enquanto_as_telas_mudam_a_aba_nao_troca_nem_se_aplica_de_novo(self):
        dialog = self.open(laptop_only())
        self.change("rate", "left")
        self.apply()
        self.show_tab("quick-menu")
        self.apply()
        self.change("size", "left")
        self.assertEqual((dialog.screen.id, len(self.service.trials), self.value("size")), ("levels", 1, "1920 × 1080"))

    def test_enquanto_as_telas_mudam_o_menu_de_energia_nao_abre(self):
        dialog = self.open(laptop_only(tv()))
        self.change("modes", "right")
        trial = self.apply()
        dialog.open_power_menu()
        gui_support.pump(400)
        self.assertEqual(dialog.mode, "levels", "a pergunta tomaria o lugar do menu")
        trial.on_event(guard.REVERTED, "")
        dialog.open_power_menu()
        self.wait_for("power")

    def test_enquanto_as_telas_mudam_o_bluetooth_nao_abre_por_cima(self):
        dialog = self.open(laptop_only(tv()))
        self.change("modes", "right")
        trial = self.apply()
        with mock.patch.object(dialog, "open_over_launcher") as opened:
            dialog.open_bluetooth()
            self.assertFalse(opened.called, "a pergunta ficaria embaixo")
            trial.on_event(guard.REVERTED, "")
            dialog.open_bluetooth()
            self.assertTrue(opened.called)

    def test_o_segundo_clique_em_manter_nao_responde_a_pergunta_seguinte(self):
        dialog = self.open(laptop_only(), profiles=None)
        self.change("rate", "left")
        self.applied()
        keep = dialog.question_buttons[1]
        keep.clicked()
        keep.clicked()
        self.assertTrue(gui_support.pump_until(lambda: dialog.question_buttons and dialog.question_buttons[1].get_label() == "Sempre"))
        self.assertEqual(self.service.remembered, 0)

    def test_a_pergunta_continua_igual_se_a_tela_nova_e_de_outro_tamanho(self):
        dialog = self.open(laptop_only())
        self.change("rate", "left")
        trial = self.applied()
        dialog.move_toward("right")
        with mock.patch.object(launcher_window, "launcher_window_size", lambda *_screen: (640, 400)):
            dialog.window.get_screen().emit("monitors-changed")
            self.assertTrue(gui_support.pump_until(lambda: dialog.window.get_size() == (640, 400) and not dialog.view_transitioning))
            self.assertEqual((dialog.mode, dialog.question.chosen), ("question", 1))
            dialog.perform("answer")
            self.wait_for("levels")
        self.assertEqual(trial.asked, ["keep"])

    def test_recusa_diz_o_motivo_e_deixa_tentar_de_novo(self):
        self.open(laptop_only())
        self.change("rate", "left")
        self.apply().on_event(guard.FAILED, f"{muffin.REFUSED}: Logical monitors not adjacent")
        self.assertIn("Logical monitors not adjacent", self.status())
        self.apply()
        self.assertEqual(len(self.service.trials), 2)

    def test_sem_o_autorandr_pergunta_se_e_para_sempre(self):
        for yes, remembered in ((False, 0), (True, 1)):
            with self.subTest(yes=yes):
                dialog = self.open(laptop_only(), profiles=None)
                self.change("rate", "left")
                self.applied()
                dialog.move_toward("right")
                dialog.perform("answer")
                self.wait_for("question")
                self.assertTrue(gui_support.pump_until(lambda: dialog.question_buttons and dialog.question_buttons[1].get_label() == "Sempre"))
                self.assertEqual(dialog.question.chosen, 0, "a outra pergunta começa em não")
                if yes:
                    dialog.move_toward("right")
                dialog.perform("answer")
                self.wait_for("levels")
                self.assertEqual(self.service.remembered, remembered)
                dialog.close()


if __name__ == "__main__":
    unittest.main()
