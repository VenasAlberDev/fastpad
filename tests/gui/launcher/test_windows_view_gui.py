"""A tela "Janelas" do Launcher: a lista e as ações sobre cada janela."""
import time
import types
import unittest
from unittest import mock

import gui_support

gui_support.bootstrap()

from sound_support import record_sounds  # noqa: E402
from windows_view_support import WindowsViewCase, wait  # noqa: E402

from system import x11_windows  # noqa: E402
from evdev import ecodes  # noqa: E402
from ui.gtk import Gdk, Gtk  # noqa: E402
from ui.launcher import windows_view  # noqa: E402


class WindowsView(WindowsViewCase):
    def test_lista_anda_e_acompanha_o_que_abre_e_fecha(self):
        dialog = self.open("Um", "Dois")
        self.assertEqual((self.titles(), self.selected()), (["Dois", "Um"], "Dois"))
        self.key("Up")
        self.assertEqual((self.selected(), dialog.focus_target), ("Dois", "bluetooth"))       # não dá a volta
        self.key("Down")
        self.key("Down")
        self.assertEqual(self.selected(), "Um")
        third = self.window("Três")
        self.assertTrue(wait(lambda: self.titles() == ["Três", "Dois", "Um"]), self.titles())
        self.assertEqual(self.selected(), "Um")
        third.stop()
        self.assertTrue(wait(lambda: self.titles() == ["Dois", "Um"]))
        self.key("Escape")
        self.settled("picker")
        self.assertEqual((dialog.screen.id, dialog.focus_target), ("quick-menu", "apps"))

    def test_cada_acao_tem_um_som_e_nada_soa_onde_nada_mudou(self):
        heard = record_sounds(self)
        self.window("Fica")
        self.open("Fecha")
        self.assertEqual(heard(), ["launcher_open", "tab"])
        for key, expected in (("Down", ["item_down"]), ("Down", []), ("Up", ["item_up"]), ("Up", ["item_up"]),
                              ("Down", ["item_down"])):
            self.key(key)
            self.assertEqual(heard(), expected, key)
        self.key("x")
        self.assertEqual(heard(), [], "o pedido ainda não é o fechamento")
        self.assertTrue(wait(lambda: self.titles() == ["Fica"]))
        self.assertEqual(heard(), ["app_close"])
        self.key("y")
        self.settled("window-actions")
        self.assertEqual(heard(), ["select"])
        self.key("Escape")
        self.settled("windows")
        self.assertEqual(heard(), ["back"])
        with mock.patch.object(x11_windows, "activate_window_id_later"):     # atrasada, ela alcançaria a janela do próximo teste
            self.key("Return")
        self.assertTrue(self.dialog.closed)
        self.assertEqual(heard(), ["press"], "sem o som de fechar o Launcher por cima")

    def test_clicar_numa_janela_soa_como_apertar_um_botao(self):
        dialog = self.open("Uma")
        heard = record_sounds(self)
        with mock.patch.object(x11_windows, "activate_window_id_later"):
            dialog.window_rows[self.xids["Uma"]].clicked()
        self.assertEqual((dialog.closed, heard()), (True, ["press"]))

    def test_ida_e_volta_entre_as_abas_guarda_a_janela_escolhida(self):
        dialog = self.open("Um", "Dois")
        self.key("Down")
        for _step in range(3):
            self.key("Page_Down")
        self.settled("programs")
        dialog.input_tracker.note_gamepad()                     # refaz as legendas e as dicas dos botões que houver
        dialog.input_tracker.note_keyboard()
        self.key("Page_Up")
        self.settled("picker")
        for _step in range(2):
            self.key("Page_Up")
        self.settled("windows")
        self.assertEqual(self.selected(), "Um")

    def test_escondida_a_lista_para_de_ser_lida_e_ao_voltar_e_relida(self):
        dialog = self.open("Um")
        with mock.patch.object(dialog, "_ask_windows", wraps=dialog._ask_windows) as ask:
            self.key("Page_Down")
            self.assertIsNone(dialog.windows_source)
            self.window("Nova")
            gui_support.pump(windows_view.REFRESH_MS + 200)
            ask.assert_not_called()
        self.key("Page_Up")
        self.assertEqual(self.titles(), ["Nova", "Um"], "já na chegada, sem esperar o relógio")

    def test_nos_botoes_do_canto_fechar_e_agir_nao_mexem_nas_janelas(self):
        dialog = self.open("Um")
        self.key("Up")
        self.assertEqual(dialog.focus_target, "bluetooth")
        self.assertTrue(dialog.windows_box.get_style_context().has_class("away"))
        self.key("x")
        self.key("y")
        self.assertEqual((dialog.windows_closing, dialog.mode, dialog.view_transitioning), ({}, "windows", False))
        self.key("Down")
        self.assertEqual((dialog.focus_target, self.selected()), ("apps", "Um"))

    def test_tecla_segurada_para_na_primeira_sem_ir_aos_botoes(self):
        dialog = self.open("Um", "Dois")
        self.key("Down")
        for _repeat in range(5):
            self.key("Up", held=True)
        self.assertEqual((dialog.focus_target, self.selected()), ("apps", "Dois"))
        dialog.on_key_release(None, None)
        self.key("Up")
        self.assertEqual(dialog.focus_target, "bluetooth")

    def test_lb_e_rb_nao_valem_nas_acoes_nem_no_ajuste(self):
        dialog = self.open("Um")
        for mode, enter in (("window-actions", lambda: self.key("y")),
                            ("window-adjust", lambda: (self.reach("adjust"), self.key("Return")))):
            enter()
            self.settled(mode)
            self.key("Page_Up")
            dialog.window_has_focus = True
            for value in (1, 0):
                dialog.process_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=310, value=value, path=""))
            gui_support.pump(60)
            self.assertEqual((dialog.mode, dialog.screen.id), (mode, "windows"))

    def test_confirmar_fecha_o_launcher_e_vai_para_a_janela_minimizada(self):
        self.window("Alvo")
        self.control.minimize(self.xids["Alvo"])
        self.assertTrue(gui_support.wait_for(lambda: self.see("Alvo").minimized))
        dialog = self.open("Outra")
        self.key("Down")
        self.assertIn("Minimizada", dialog.window_rows[self.xids["Alvo"]].detail.get_text())
        self.key("Return")
        self.assertTrue(dialog.closed)
        self.assertIsNone(dialog.window_control)
        self.assertTrue(wait(lambda: self.control._windows("_NET_ACTIVE_WINDOW") == [self.xids["Alvo"]]))
        self.assertFalse(self.see("Alvo").minimized)

    def test_fechar_tira_da_lista_e_avisa_quando_a_janela_nao_fecha(self):
        self.window("Teimosa", stubborn=True)
        dialog = self.open("Fecha")
        self.key("x")
        self.assertTrue(wait(lambda: self.titles() == ["Teimosa"]))
        self.assertEqual(self.selected(), "Teimosa")
        self.key("x")
        detail = dialog.window_rows[self.xids["Teimosa"]].detail
        self.assertEqual(detail.get_text(), "Fechando…")
        dialog.windows_closing[self.xids["Teimosa"]] -= windows_view.CLOSE_SECONDS      # o prazo venceu
        self.assertTrue(wait(lambda: "Aperte ENTER para" in detail.get_text()), detail.get_text())
        dialog.input_tracker.note_gamepad()
        self.assertTrue(wait(lambda: "Aperte A para" in detail.get_text()), detail.get_text())
        self.control.minimize(self.xids["Teimosa"])
        self.assertTrue(wait(lambda: "Minimizada" in detail.get_text()), "o aviso sai quando a janela muda")

    def test_a_que_fecha_com_as_acoes_de_outra_na_tela_soa_como_fechada(self):
        """Só a lista a esquecia: passado o prazo, tocava o som de erro de uma janela que fechou."""
        self.window("Fica")
        dialog = self.open("Fecha")
        self.key("x")
        dialog.target_xid = self.xids["Fica"]
        dialog.windows_closing[self.xids["Fecha"]] -= windows_view.CLOSE_SECONDS     # o prazo vence com ela já fechada
        heard = record_sounds(self)
        dialog.mode = "window-actions"
        self.assertTrue(wait(lambda: self.see("Fecha") is None))
        dialog._refresh_windows()
        self.assertEqual((heard(), dialog.windows_closing), (["app_close"], {}))
        dialog._refresh_windows()
        self.assertEqual(heard(), [], "uma vez só")

    def test_o_aviso_sai_quando_a_selecao_deixa_a_janela(self):
        dialog = self.open("Um", "Dois")
        dialog.window_statuses[self.xids["Dois"]] = "Aviso"
        dialog._show_windows(dialog.open_windows)
        detail = dialog.window_rows[self.xids["Dois"]].detail
        self.key("Up")                                          # já na primeira: vai aos botões, e a janela é a mesma
        self.assertEqual(detail.get_text(), "Aviso")
        self.key("Down")
        self.assertEqual((dialog.focus_target, detail.get_text()), ("apps", "Aviso"))
        self.key("Down")
        self.assertNotEqual(detail.get_text(), "Aviso")

    def test_tecla_de_fechar_segurada_fecha_uma_so(self):
        self.open("Um", "Dois")
        self.key("x", held=True)
        self.assertTrue(wait(lambda: self.titles() == ["Um"]))
        for _repeat in range(5):
            self.key("x", held=True)
        gui_support.pump(700)
        self.assertEqual(self.titles(), ["Um"])
        self.key("x")                                           # solta: a próxima vale
        self.key("x")
        self.assertTrue(wait(lambda: not self.titles()))

    def test_reabrir_logo_depois_de_voltar_continua_atualizando(self):
        dialog = self.open("Um")
        self.key("Escape")
        self.settled("picker")
        dialog.show_screen(next(each for each in dialog.screens if each.id == "windows"))
        self.settled("windows")
        self.assertIsNotNone(dialog.windows_source)
        self.window("Nova")
        self.assertTrue(wait(lambda: self.titles() == ["Nova", "Um"]), self.titles())

    def test_acoes_nao_abrem_para_a_vizinha_da_que_fechou(self):
        dialog = self.open("Um", "Dois")
        dialog._refresh_windows = lambda: True
        left = [window for window in dialog.open_windows if window.title == "Um"]
        ask = dialog._ask_windows
        dialog._ask_windows = lambda name, *rest: left if name == "windows" else ask(name, *rest)     # "Dois" acabou de fechar
        self.key("y")
        gui_support.pump(300)
        self.assertEqual((dialog.mode, self.selected()), ("windows", "Um"))

    def test_foco_perdido_mais_tarde_tambem_volta(self):
        dialog = self.open("Um")
        gui_support.pump(900)                                   # terminam as conferências de foco da abertura
        lost_at = time.monotonic() + 0.45                       # depois de duas conferências
        with mock.patch.object(dialog, "start_focus_acquisition") as regain, \
                mock.patch.object(dialog.window, "is_active", side_effect=lambda: time.monotonic() < lost_at):
            dialog._regain_focus()
            self.assertTrue(wait(lambda: regain.called))

    def test_lista_vazia(self):
        dialog = self.open()
        self.assertTrue(dialog.windows_empty.get_visible())
        for name in ("Down", "x", "y", "Return"):
            self.key(name)
        self.assertEqual(dialog.mode, "windows")

    def test_todas_as_acoes_alcancaveis_e_posicao_aplicada(self):
        dialog = self.open("Lado")
        self.key("y")
        self.settled("window-actions")
        for action in list(dialog.action_buttons):
            self.reach(action)
        self.reach("right")
        self.assertEqual(dialog.place_name.get_text(), "Metade direita")
        self.key("Return")
        self.settled("windows")
        area = dialog._areas()[0]
        half = (area[2] // 2, area[1], area[2] // 2, area[3])
        self.assertTrue(wait(lambda: self.control.frame(self.xids["Lado"]) == half), self.control.frame(self.xids["Lado"]))
        self.assertFalse(dialog.closed)

    def test_maximizada_vai_para_a_metade_e_estados_vao_e_voltam(self):
        self.open("Estados")
        for action, state, value in (("maximize", "maximized", True), ("left", "maximized", False),
                                     ("fullscreen", "fullscreen", True), ("leave-fullscreen", "fullscreen", False),
                                     ("minimize", "minimized", True)):
            self.do(action)
            self.assertTrue(wait(lambda: getattr(self.see("Estados"), state) is value), action)
            self.settled("windows")
            wait(lambda: getattr(self.dialog.target_window, state) is value)

    def test_acao_numa_minimizada_a_mostra_e_o_launcher_recupera_o_foco(self):
        self.window("Some")
        self.control.minimize(self.xids["Some"])
        self.assertTrue(gui_support.wait_for(lambda: self.see("Some").minimized))
        dialog = self.open()
        self.do("left")
        self.assertTrue(wait(lambda: not self.see("Some").minimized))
        self.assertTrue(wait(dialog.window.is_active))

    def test_pelo_controle(self):
        dialog = self.open("Um", "Dois")
        dialog.window_has_focus = True
        dialog.reader = types.SimpleNamespace(axis_values=lambda: self.axes, accept=lambda event: True, grabbed=True,
                                              set_grabbed=lambda enabled: enabled)
        dialog.stop_gamepads = lambda: None

        def press(name):
            for value in (1, 0):
                dialog.process_event(types.SimpleNamespace(
                    type=ecodes.EV_KEY, code=dialog.button_mapping[name], value=value, path=""))
            gui_support.pump(150)
        press("dpad_down")
        self.assertEqual(self.selected(), "Um")
        self.assertIn("X", dialog.hint_label.get_text())
        self.axes = {ecodes.ABS_Y: -1.0}
        dialog.handle_axis_transition(ecodes.ABS_Y, -1)
        self.assertEqual(self.selected(), "Dois")
        press("edit")
        self.settled("window-actions")
        press("back")
        self.settled("windows")
        press("back")
        self.settled("picker")

    def use_stick(self, dialog):
        dialog.reader = types.SimpleNamespace(axis_values=lambda: self.axes, grabbed=True,
                                              set_grabbed=lambda enabled: enabled)
        dialog.stop_gamepads = lambda: None

    def push(self, x, y, axis=ecodes.ABS_Y):
        """O analógico passou do limite no eixo `axis`, com a alavanca em (x, y)."""
        self.axes = {ecodes.ABS_X: x, ecodes.ABS_Y: y}
        self.dialog.handle_axis_transition(axis, 1 if self.axes[axis] > 0 else -1)

    def test_analogico_sobe_tao_rapido_quanto_desce(self):
        dialog = self.open("Um", "Dois", "Três", "Quatro")
        self.use_stick(dialog)
        for _push in range(3):
            self.push(0.0, 1.0)
        self.assertEqual(self.selected(), "Um")
        for _push in range(3):                                  # sem espera entre os empurrões
            self.push(0.0, -1.0)
        self.assertEqual(self.selected(), "Quatro")

    def test_log_diz_o_que_a_lista_fez_com_cada_direcao(self):
        self.open("Um", "Dois")
        with self.assertLogs("fastpad", "DEBUG") as logged:
            self.key("Down")
            self.key("Down")
        moves = [line for line in logged.output if "List of windows" in line]
        self.assertEqual(len(moves), 2, moves)
        self.assertIn("down -> 2 of 2", moves[0])
        self.assertNotIn("already", moves[0])
        self.assertIn("already at the end", moves[1])

    def test_analogico_inclinado_anda_um_passo_por_empurrao(self):
        dialog = self.open("Um", "Dois", "Três")
        self.use_stick(dialog)
        for x in (-0.7, 0.7):
            for y, expected in ((1.0, "Dois"), (1.0, "Um"), (-1.0, "Dois"), (-1.0, "Três")):
                self.push(x, y)
                self.push(x, y, ecodes.ABS_X)                   # o outro eixo passa do limite logo depois
                self.assertEqual(self.selected(), expected, (x, y))

    def test_analogico_nas_acoes_segue_o_eixo_mais_empurrado(self):
        dialog = self.open("Um")
        self.use_stick(dialog)
        self.key("y")
        self.settled("window-actions")
        with mock.patch.object(dialog, "move_in_windows") as moved:
            self.push(0.5, -1.0)
            self.push(0.5, -1.0, ecodes.ABS_X)
            self.push(0.0, -1.0)
            self.push(-1.0, -0.5, ecodes.ABS_X)
        self.assertEqual([call.args[0] for call in moved.call_args_list], ["up", "up", "left"])

    def test_destaque_muda_na_hora_com_tema_que_anima_botoes(self):
        """O Mint-Y anima o botão sob o ponteiro, e o destaque dessa linha chegava atrasado."""
        theme = Gtk.CssProvider()
        theme.load_from_data(b"button, button.flat, button.flat:hover { transition: all 5s linear; }")
        screen = Gdk.Screen.get_default()
        Gtk.StyleContext.add_provider_for_screen(screen, theme, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.addCleanup(Gtk.StyleContext.remove_provider_for_screen, screen, theme)
        dialog = self.open("Um", "Dois")
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-enable-animations", True)
        self.addCleanup(settings.reset_property, "gtk-enable-animations")
        Gdk.Display.get_default().get_default_seat().get_pointer().warp(screen, 0, 0)
        gui_support.pump(100)

        def color(title):
            row = dialog.window_rows[self.xids[title]]
            x, y = row.translate_coordinates(dialog.window, 20, 5)
            return Gdk.pixbuf_get_from_window(dialog.window.get_window(), x, y, 1, 1).get_pixels()[:3]
        lit, unlit = color("Dois"), color("Um")
        self.assertNotEqual(lit, unlit)
        self.key("Down")
        self.assertTrue(wait(lambda: (color("Um"), color("Dois")) == (lit, unlit), 1000), (color("Um"), color("Dois")))

    def test_a_lista_rola_junto_com_o_destaque(self):
        dialog = self.open("Um", "Dois")
        dialog.windows_scroller.set_size_request(-1, 60)
        dialog.windows_scroller.set_vexpand(False)
        dialog.windows_scroller.get_parent().set_child_packing(dialog.windows_scroller, False, False, 0, Gtk.PackType.START)
        scroll = dialog.windows_scroller.get_vadjustment()
        last = dialog.window_rows[self.xids["Um"]]
        self.assertTrue(wait(lambda: last.get_allocated_height() > 1        # as linhas já têm lugar, e não cabem todas
                             and 1 < scroll.get_page_size() < last.get_allocation().y + last.get_allocated_height()))
        before = scroll.get_value()
        self.key("Down")                                        # sem deixar o laço rodar: nenhum quadro fora do lugar
        self.assertGreater(scroll.get_value(), before)
        gui_support.pump(100)
        scroll.set_value(0)                                     # a roda do mouse: a atualização da lista não a desfaz
        gui_support.pump(windows_view.REFRESH_MS * 2 + 200)
        self.assertEqual(scroll.get_value(), 0)

    def test_a_reativacao_tardia_usa_a_mesma_janela(self):
        dialog = self.open("Alvo")
        with mock.patch.object(x11_windows, "activate_window_id_later") as later:
            dialog.window_rows[self.xids["Alvo"]].clicked()
        later.assert_called_once_with(self.xids["Alvo"])


if __name__ == "__main__":
    unittest.main()
