"""Categorias do menu rápido: a fileira acima dos cartões, pelos gatilhos, e o que cada uma lembra."""
import types
import unittest
from unittest import mock

import gui_support

gui_support.bootstrap()

from evdev import ecodes  # noqa: E402
from launcher_tabs_support import A, APPS, B, CATEGORIES, LB, LT, RB, RT, Finished, TabsCase  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import write_config  # noqa: E402
from ui.gtk import Gdk  # noqa: E402

DPAD = {"up": (ecodes.ABS_HAT0Y, -1), "down": (ecodes.ABS_HAT0Y, 1), "left": (ecodes.ABS_HAT0X, -1), "right": (ecodes.ABS_HAT0X, 1)}


class Categories(TabsCase):
    def go(self, dialog, *directions):
        for direction in directions:
            code, value = DPAD[direction]
            dialog.window_has_focus, dialog.last_axis_move = True, 0
            dialog.process_event(types.SimpleNamespace(type=ecodes.EV_ABS, code=code, value=value, path=""))
            gui_support.pump(30)

    def test_abre_em_launchers_com_todos_a_esquerda(self):
        dialog = self.make(default_application="Solto")
        self.assertEqual([each.name for each in dialog.categories], ["Todos", "Launchers", "Jogos", "Vídeos", "Vazia"])
        self.assertEqual((self.shown(dialog), self.place(dialog)), (["Solto"], ("Launchers", "Solto", "apps")))
        self.tap(dialog, LT)
        self.assertEqual((self.shown(dialog), dialog.category.name), (["Um", "Filme", "Dois", "Série", "Solto"], "Todos"))

    def test_opcao_inicial_de_outra_categoria_abre_em_todos(self):
        dialog = self.make(default_application="Série")
        self.assertEqual((self.shown(dialog), self.place(dialog)),
                         (["Um", "Filme", "Dois", "Série", "Solto"], ("Todos", "Série", "apps")))

    def test_a_pergunta_do_y_nao_oferece_todos(self):
        dialog = self.make()
        self.assertEqual(dialog.category.name, "Todos")
        dialog.ask_category(types.SimpleNamespace(name="Novo"))
        self.settled(dialog, "choose-category")
        self.assertEqual(([each.name for each in dialog.choices], dialog.choice_rail.index),
                         (["Launchers", "Jogos", "Vídeos", "Vazia"], 0))

    def test_sem_launchers_abre_em_todos_e_a_pergunta_so_tem_as_criadas(self):
        dialog = self.make(launcher_tabs=CATEGORIES[1:], default_application="Solto")
        self.assertEqual(([each.name for each in dialog.categories], self.place(dialog)),
                         (["Todos", "Jogos", "Vídeos", "Vazia"], ("Todos", "Solto", "apps")))
        self.assertEqual([each.name for each in dialog.choices_to_add()], ["Jogos", "Vídeos", "Vazia"])

    def test_so_com_todos_a_vista_o_programa_novo_fica_sem_categoria(self):
        dialog = self.make(launcher_tabs=CATEGORIES[1:], default_application="Solto",
                           hidden_categories=[each["id"] for each in CATEGORIES[1:]])
        self.assertEqual([each.name for each in dialog.choices_to_add()], ["Todos"])
        program = types.SimpleNamespace(name="Novo", app={"name": "Novo", "command": "/bin/novo"})
        dialog.add_program(program, dialog.choices_to_add()[0])
        self.assertEqual((dialog.apps[-1]["name"], dialog.apps[-1]["tab"], dialog.category.name), ("Novo", "", "Todos"))

    def test_launchers_com_outro_nome_e_lugar_continua_com_os_sem_categoria(self):
        dialog = self.make(launcher_tabs=[*CATEGORIES[1:], {**CATEGORIES[0], "name": "Lojas"}], default_application="Solto")
        self.assertEqual((dialog.categories[-1].name, self.shown(dialog)), ("Lojas", ["Solto"]))

    def test_so_com_o_controle_troca_de_categoria_abre_e_volta(self):
        dialog = self.make()
        for _step in range(3):
            self.tap(dialog, RT)
        self.assertEqual((self.shown(dialog), self.place(dialog)), (["Filme", "Série"], ("Vídeos", "Filme", "apps")))
        self.go(dialog, "right")
        self.assertEqual(self.place(dialog), ("Vídeos", "Série", "apps"))
        self.tap(dialog, A)
        self.settled(dialog, "confirm")
        self.assertEqual(dialog.current_app["name"], "Série")
        self.tap(dialog, B)
        self.settled(dialog, "picker")
        self.assertEqual((self.shown(dialog), self.place(dialog)), (["Filme", "Série"], ("Vídeos", "Série", "apps")))

    def test_a_fileira_nao_recebe_a_selecao(self):
        """Como a barra de abas: "cima" passa direto, e os gatilhos trocam esteja a seleção onde estiver."""
        dialog = self.make()
        self.go(dialog, "up")
        self.assertEqual(dialog.focus_target, "bluetooth")
        self.tap(dialog, RT)
        self.assertEqual((dialog.category.name, dialog.focus_target), ("Launchers", "bluetooth"))
        self.go(dialog, "down")
        self.assertEqual(self.place(dialog), ("Launchers", "Solto", "apps"))

    def test_para_nas_pontas_e_cada_uma_lembra_o_cartao(self):
        dialog = self.make()
        self.tap(dialog, LT)
        self.assertEqual(dialog.category.name, "Todos")
        self.tap(dialog, RT)
        self.tap(dialog, RT)
        self.go(dialog, "right")
        self.tap(dialog, RT)
        self.tap(dialog, LT)
        self.assertEqual(self.place(dialog), ("Jogos", "Dois", "apps"))
        x = lambda index: dialog.card_canvas.child_get_property(dialog.app_buttons[index], "x")  # noqa: E731
        self.assertEqual(x(2) - x(0), dialog.card_step, "lado a lado, sem buraco dos outros")
        for _step in range(5):
            self.tap(dialog, RT)
        self.assertEqual(dialog.category.name, "Vazia")

    def heights(self, dialog, action, milliseconds=420):
        """As alturas por que passa o cartão que termina selecionado, da ação em diante, sem repetir as seguidas."""
        seen, move = {}, dialog.card_canvas.move

        def watch(button, x, y):
            heights = seen.setdefault(button, [])
            if heights[-1:] != [y - dialog.card_base_y]:
                heights.append(y - dialog.card_base_y)
            move(button, x, y)

        with mock.patch.object(dialog.card_canvas, "move", watch):
            action()
            gui_support.pump(milliseconds)
        return seen[dialog.app_buttons[dialog.selection]]

    def test_o_cartao_selecionado_nao_pula_ao_trocar_de_categoria(self):
        dialog = self.make()
        gui_support.pump(300)
        self.tap(dialog, RT)            # em "Todos", o cartão que vem a seguir já está à vista, na base
        for code in (RT, RT, LT):
            self.assertEqual(self.heights(dialog, lambda: self.tap(dialog, code)), [-6], "com a seleção no cartão")
        rising = self.heights(dialog, lambda: self.go(dialog, "up"))
        self.assertEqual((rising, rising[-1]), (sorted(rising), 0), "desce à base e fica")
        for code in (RT, LT, RT):       # entre Jogos e Vídeos: em "Vazia" não há cartão selecionado para medir
            self.assertEqual(self.heights(dialog, lambda: self.tap(dialog, code)), [0], "com a seleção no canto")
        lifted = self.heights(dialog, lambda: self.go(dialog, "down"))
        self.assertEqual((lifted, lifted[-1]), (sorted(lifted, reverse=True), -6), "sobe e fica")

    def test_o_cartao_de_aplicativo_aberto_nao_pula_ao_trocar_de_categoria(self):
        self.running = {0, 1, 2, 3}
        dialog = self.make()
        self.assertTrue(gui_support.pump_until(lambda: dialog.running_app_indices == self.running))
        gui_support.pump(400)
        for direction in ("up", RT, RT, LT, "down", RT):
            act = self.go if isinstance(direction, str) else self.tap
            heights = self.heights(dialog, lambda: act(dialog, direction))
            steps = [abs(after - before) for before, after in zip(heights, heights[1:])]
            self.assertLessEqual(max(steps, default=0), 3, (direction, heights))

    def test_a_vazia_nao_age_sobre_os_outros(self):
        dialog = self.make()
        dialog.choose_category(4)
        dialog.click_category(4)
        self.assertEqual((self.shown(dialog), dialog.empty_label.get_mapped(), dialog.focus_target), ([], True, "apps"))
        dialog.running_app_indices = {0, 1, 2, 3}
        dialog.open_over_launcher = lambda _command: self.fail("editou um aplicativo que não está à vista")
        dialog.choose_app = lambda _index: self.fail("abriu um aplicativo que não está à vista")
        self.go(dialog, "down", "right")
        self.tap(dialog, A)
        for intent in ("edit-app", "close-app"):
            dialog.perform(intent)
        self.assertEqual((dialog.focus_target, dialog.closing_app_indices, dialog.mode, dialog.closed),
                         ("apps", set(), "picker", False))
        self.tap(dialog, RB)
        self.tap(dialog, LB)
        self.assertEqual((dialog.category.name, dialog.focus_target), ("Vazia", "apps"), "de volta à aba")
        self.go(dialog, "up", "down")
        self.assertEqual(dialog.focus_target, "apps", "vai ao canto e volta")

    def test_roda_do_mouse_ate_a_vazia_nao_deixa_um_aplicativo_escondido_selecionado(self):
        dialog = self.make()
        self.assertEqual(dialog.focus_target, "apps")
        dialog.choose_category(4)
        self.assertEqual((dialog.card_indices, dialog.focus_target), ((), "apps"))
        dialog.choose_app = lambda index: self.fail(f"abriu {index}, que não está à vista")
        self.tap(dialog, A)

    def test_inicio_automatico_que_falha_nao_seleciona_um_cartao_escondido(self):
        dialog = self.make(applications=[*APPS[:3], {**APPS[3], "autostart_on_connect": True}, APPS[4]],
                           any_controller=True, default_application="Solto")
        dialog.device_fingerprint = "serial:A"
        dialog.launch = lambda: None                    # o comando não existe mais: o Launcher continua aberto
        dialog.autostart_app_for_connected_device()
        gui_support.wait_app(dialog)
        self.assertEqual((dialog.current_app["name"], self.place(dialog)), ("Série", ("Launchers", "Solto", "apps")))

    def test_a_fileira_nao_empurra_os_cartoes_para_baixo(self):
        for size, slack in (((900, 550), 6), ((640, 400), 25)):
            tops = []
            for some in (CATEGORIES, []):
                dialog = self.make(size=size, launcher_tabs=some)
                tops.append(dialog.card_canvas.translate_coordinates(dialog.window, 0, 0)[1])
                dialog.close()
            self.assertLessEqual(tops[0] - tops[1], slack, (size, tops))

    def test_so_a_que_tem_nome_aparece(self):
        dialog = self.make(launcher_tabs=[])
        self.assertIsNone(dialog.category_rail)
        self.go(dialog, "up")
        self.assertEqual((dialog.focus_target, len(self.shown(dialog))), ("bluetooth", 5))

    def test_mouse_escolhe_a_categoria_e_vai_aos_cartoes(self):
        dialog = self.make(mode="keyboard")
        dialog.category_rail.cells[3].clicked()
        self.assertEqual(self.place(dialog), ("Vídeos", "Filme", "apps"))
        dialog.app_buttons[3].clicked()                 # não era o selecionado
        self.settled(dialog, "confirm")
        dialog.handle_back()
        self.settled(dialog, "picker")
        self.assertEqual(self.place(dialog), ("Vídeos", "Série", "apps"))

    def test_atalho_abre_aplicativo_de_outra_categoria(self):
        dialog = self.make(applications=[*APPS[:3], {**APPS[3], "shortcut_buttons": [LB, A]}])
        dialog.choose_category(2)
        self.tap(dialog, LB, A)
        self.assertTrue(gui_support.pump_until(lambda: dialog.closed))
        self.assertEqual(dialog.current_app["name"], "Série")

    def test_inicio_automatico_vale_em_qualquer_categoria_e_aba(self):
        for leave in (lambda dialog: dialog.choose_category(2), lambda dialog: dialog.change_tab(1)):
            dialog = self.make(applications=[*APPS[:3], {**APPS[3], "autostart_on_connect": True}], any_controller=True)
            dialog.device_fingerprint = "serial:A"
            leave(dialog)
            dialog.autostart_app_for_connected_device()
            gui_support.wait_app(dialog)
            self.assertEqual((dialog.current_app["name"], dialog.closed), ("Série", True))

    def test_tecla_segurada_percorre_a_fileira_sem_ficar_para_tras(self):
        many = [{"id": str(n), "name": f"Categoria {n}", "icon": ""} for n in range(12)]
        dialog = self.make(launcher_tabs=many, mode="keyboard")
        event = types.SimpleNamespace(keyval=Gdk.KEY_End, state=Gdk.ModifierType(0))
        dialog.choose_category(1)
        gui_support.pump(400)
        rail, behind = dialog.category_rail, []
        for _step in range(9):
            dialog.on_key(None, event)
            gui_support.pump(30)
            behind.append(dialog.category_index - rail.get_hadjustment().get_value() / rail.cell_width)
        self.assertEqual(dialog.category_index, 10)
        self.assertLess(max(behind), 1.5, behind)

    def test_diagonal_do_analogico_nos_cartoes_nao_troca_de_categoria(self):
        dialog = self.make()
        axes = {ecodes.ABS_X: 0.9, ecodes.ABS_Y: -0.8}
        dialog.reader = types.SimpleNamespace(axis_values=lambda: axes, active=False, grabbed=False, stop=lambda: None,
                                              set_grabbed=lambda _on: False)
        dialog.handle_axis_transition(ecodes.ABS_Y, -1)
        dialog.handle_axis_transition(ecodes.ABS_X, 1)
        self.assertEqual((dialog.focus_target, dialog.category.name), ("bluetooth", "Todos"))

    def test_editor_muda_a_categoria_do_aplicativo(self):
        dialog = self.make()
        dialog.choose_category(2)
        write_config({**STORE.load(), "applications": [{**APPS[0], "tab": "v"}, *APPS[1:]]})
        dialog.app_editor_process, dialog.app_editor_active, dialog.app_editor_name = Finished(), True, "Um"
        dialog._poll_app_editor()
        gui_support.pump(100)
        self.assertEqual((self.shown(dialog), self.place(dialog)), (["Um", "Filme", "Série"], ("Vídeos", "Um", "apps")))

    def test_editor_nao_muda_o_cartao_escolhido_em_todos(self):
        dialog = self.make(default_application="Dois")
        write_config({**STORE.load(), "applications": [{**APPS[0], "name": "Outro"}, *APPS[1:]]})
        dialog.app_editor_process, dialog.app_editor_active, dialog.app_editor_name = Finished(), True, "Dois"
        dialog._poll_app_editor()
        gui_support.pump(100)
        self.assertEqual(self.place(dialog), ("Todos", "Dois", "apps"))

    def test_os_cartoes_entram_pelo_lado_para_onde_se_andou(self):
        dialog = self.make()
        gui_support.pump(200)
        for code, side in ((RT, 1), (LT, -1)):
            xs, move = [], dialog.card_canvas.move
            with mock.patch.object(dialog.card_canvas, "move", lambda button, x, y: (xs.append((button, x)), move(button, x, y))):
                dialog.change_category(side)
                gui_support.pump(20)
                opacity = dialog.app_buttons[dialog.selection].get_opacity()
                gui_support.pump(400)
            path = [x for button, x in xs if button is dialog.app_buttons[dialog.selection]]
            place = dialog._card_target_x(dialog.selection, dialog.selection)
            path = path[path.index(max(path, key=lambda x: abs(x - place))):]
            self.assertGreater((path[0] - place) * side, 60, path)
            self.assertEqual((path[-1], path), (place, sorted(path, reverse=side > 0)), "sem voltar atrás")
            self.assertLess(opacity, 0.7)
            self.assertAlmostEqual(dialog.app_buttons[dialog.selection].get_opacity(), 1.0, places=1)

    def test_sair_da_vazia_no_meio_da_entrada_nao_deixa_o_aviso_apagado(self):
        dialog = self.make()
        dialog.choose_category(len(dialog.categories) - 1)
        gui_support.pump(20)
        self.assertLess(dialog.empty_label.get_opacity(), 0.7)
        dialog.change_tab(1)
        gui_support.pump(500)
        dialog.change_tab(-1)
        self.settled(dialog, "picker")
        self.assertTrue(dialog.empty_label.get_visible())
        self.assertEqual(dialog.empty_label.get_opacity(), 1.0)

    def test_categoria_oculta_sai_da_fileira_e_os_aplicativos_ficam_em_todos(self):
        dialog = self.make(hidden_categories=["g", "launchers"], default_application="Um")
        self.assertEqual([each.name for each in dialog.categories], ["Todos", "Vídeos", "Vazia"])
        self.assertEqual((self.place(dialog), len(self.shown(dialog))), (("Todos", "Um", "apps"), 5))

    def test_sem_a_categoria_da_opcao_inicial_nem_todos_abre_no_que_ha(self):
        dialog = self.make(hidden_categories=["g", "*"], default_application="Um")
        self.assertEqual((self.shown(dialog), self.place(dialog)), (["Solto"], ("Launchers", "Solto", "apps")))

    def test_com_uma_so_a_vista_nao_ha_fileira_e_os_gatilhos_nao_fazem_nada(self):
        dialog = self.make(hidden_categories=["g", "launchers", "v", "z"])
        self.assertIsNone(dialog.category_rail)
        self.tap(dialog, RT)
        self.assertEqual((len(self.shown(dialog)), self.place(dialog)), (5, ("Todos", "Um", "apps")))

    def test_gatilho_de_um_atalho_so_troca_ao_ser_solto_sozinho(self):
        dialog = self.make(applications=[*APPS[:3], {**APPS[3], "shortcut_buttons": [RT, A]}])
        self.send(dialog, RT)
        gui_support.pump(60)
        self.assertEqual(dialog.category.name, "Todos")
        self.send(dialog, RT, 0)
        gui_support.pump(60)
        self.assertEqual(dialog.category.name, "Launchers")

    def test_as_pontas_da_fileira_mostram_o_que_troca(self):
        for mode, keys in (("gamepad", ["LT", "RT"]), ("keyboard", ["HOME", "END"])):
            dialog = self.make(mode=mode)
            self.assertEqual([key.get_text() for key in dialog.category_rail.keys], keys)


if __name__ == "__main__":
    unittest.main()
