"""A aba Todos os aplicativos: a lista por categoria, abrir e pôr no menu rápido."""
import shlex
import subprocess
import tempfile
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from sound_support import record_sounds  # noqa: E402
from config import schema  # noqa: E402
from config.store import STORE  # noqa: E402
from launcher import app_actions, catalog  # noqa: E402
from system import processes  # noqa: E402
from ui.common import installed_programs  # noqa: E402
from ui.launcher import programs, window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
from evdev import ecodes  # noqa: E402
from ui.gtk import Gdk, Gio, Gtk  # noqa: E402

KEYS = {"up": "Up", "down": "Down", "left": "Left", "right": "Right", "edit": "y", "back": "Escape", "confirm": "Return"}


def menu():
    """Três categorias; "Muitos" não cabe na tela, e Writer e Calc dividem o executável."""
    many = [catalog.Program(f"m{n}", catalog.quick_menu_app(f"Programa {n:02}", f"/bin/programa{n:02}")) for n in range(40)]
    game = catalog.Program("j", catalog.quick_menu_app("Jogo", "/bin/jogo"))
    writer = catalog.Program("w", catalog.quick_menu_app("Writer", "libreoffice --writer"))
    calc = catalog.Program("c", catalog.quick_menu_app("Calc", "libreoffice --calc"))
    everything = [*many, game, writer, calc]
    catalog.mark_shared(everything)
    return catalog.arrange([catalog.Category("Many", "Muitos", None, list(many)),
                            catalog.Category("Games", "Jogos", None, [game]),
                            catalog.Category("Office", "Escritório", None, [writer, calc])], everything)


class TodosOsAplicativos(unittest.TestCase):
    def setUp(self):
        for target, name, value in ((programs, "read_menu", menu),
                                    (launcher_window.ControllerDialog, "refresh_running_apps", lambda *_a: False),
                                    # sem controle de verdade, a captura "falharia" e o Launcher ignoraria os eventos
                                    (launcher_window.ControllerDialog, "_set_device_grabbed", lambda _self, on: on)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.launched = []
        patch = mock.patch.object(app_actions, "launch", lambda app: self.launched.append(app["name"]))
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, apps=("Um", "Dois"), confirm=False, categories=()):
        config = schema.normalize({
            "config_version": schema.CONFIG_VERSION, "confirm_before_launch": confirm,
            "launcher_tabs": [schema.LAUNCHERS_CATEGORY] * bool(categories) + [
                {"id": f"c{n}", "name": name} for n, name in enumerate(categories)],
            "applications": [{"name": name, "command": f"/bin/{name.lower()}"} for name in apps]})
        STORE.save(config)
        self.d = launcher_window.ControllerDialog(None, config, initial_input_mode="gamepad")
        self.addCleanup(lambda: self.d.closed or self.d.close())
        self.d.show()
        gui_support.wait_shown(self.d.window)
        self.d.window_has_focus = True
        return self.d

    def key(self, name, held=False):
        code = Gdk.keyval_from_name(KEYS[name])
        event = types.SimpleNamespace(keyval=code, state=Gdk.ModifierType(0))
        self.d.on_key(None, event)
        if not held:
            self.d.on_key_release(None, event)
        gui_support.wait_app(self.d)

    def wait_mode(self, mode):
        self.assertTrue(gui_support.pump_until(lambda: self.d.mode == mode and not self.d.view_transitioning), self.d.mode)

    def enter(self, **options):
        self.open(**options)
        return self.visit()

    def show_programs(self):
        self.d.show_screen(next(each for each in self.d.screens if each.id == "programs"))

    def visit(self):
        self.show_programs()
        self.assertEqual((self.d.mode, self.d.focus_target), ("programs", "apps"))
        self.assertTrue(gui_support.pump_until(lambda: self.d.programs_view is not None))
        gui_support.pump(30)
        return self.d.programs_view

    def pad(self, code, value, kind=ecodes.EV_KEY):
        self.d.last_axis_move = 0
        self.d.process_event(types.SimpleNamespace(type=kind, code=code, value=value, path=""))
        gui_support.pump(30)

    def test_tudo_se_alcanca_pelas_direcoes(self):
        view = self.enter()
        reached = set()
        for _category in view.categories:
            while view.move("up"):
                pass
            reached.add(view.selected.id)
            while view.move("down"):
                reached.add(view.selected.id)
                self.assertIn(view.selected, [row.program for row in view.rows if row.get_style_context().has_class("selected")])
            self.key("right")
        self.assertEqual(reached, {program.id for program in view.categories[0].programs})
        self.assertEqual(view.category.name, "Muitos")
        self.assertFalse(view.move("right"), "não dá a volta")

    def test_categoria_escolhida_mostra_so_os_programas_dela_e_lembra_o_lugar(self):
        view = self.enter()
        shown = lambda: [row.program.name for row in view.rows if row.program]  # noqa: E731
        self.assertEqual([each.name for each in view.categories], ["Todos os aplicativos", "Escritório", "Jogos", "Muitos"])
        self.key("right")
        self.assertEqual(shown(), ["Calc", "Writer"])
        self.key("down")
        self.key("right")
        self.assertEqual(shown(), ["Jogo"])
        self.key("left")
        self.assertEqual(view.selected.name, "Writer")

    def test_a_categoria_escolhida_fica_no_centro(self):
        view = self.enter(apps=("A", "B", "C", "D", "E", "F"))      # muitos cartões alargam a janela
        for _step in range(3):
            self.key("right")
        gui_support.pump_until(lambda: not view.rail.sliding)
        cell, rail = view.cells[3], view.rail
        for around in (rail, self.d.window):
            x, _y = cell.translate_coordinates(around, 0, 0)
            self.assertAlmostEqual(x + cell.get_allocated_width() / 2, around.get_allocated_width() / 2, delta=2)

    def test_o_trilho_acompanha_a_tecla_segurada(self):
        """A repetição do teclado (30 ms) é mais curta que o deslizar: ele não pode recomeçar parado a cada passo."""
        many = [catalog.Category(f"c{n}", f"Categoria {n}", None, [catalog.Program(
            f"p{n}", catalog.quick_menu_app(f"Programa {n}", f"/bin/p{n}"))]) for n in range(12)]
        with mock.patch.object(programs, "read_menu", lambda: many):
            view = self.enter()
        cell = view.cells[0].get_allocated_width()
        behind = []
        for _step in range(9):
            self.key("right")
            gui_support.pump(30)
            behind.append(view.category_index - view.rail.get_hadjustment().get_value() / cell)
        self.assertEqual(view.category_index, 9)
        self.assertLess(max(behind), 1.5, behind)

    def test_controle_direcional_troca_de_categoria_e_y_adiciona(self):
        view = self.enter()
        self.pad(ecodes.ABS_HAT0X, 1, ecodes.EV_ABS)
        self.assertEqual(view.category.id, "Office")
        self.pad(ecodes.ABS_HAT0X, -1, ecodes.EV_ABS)
        self.assertEqual(view.category.id, catalog.ALL)
        self.pad(self.d.button_mapping["edit"], 1)
        self.assertEqual(self.d.apps[-1]["name"], view.selected.name)

    def test_segurar_o_direcional_repete_ate_soltar(self):
        view = self.enter()
        self.pad(ecodes.ABS_HAT0Y, 1, ecodes.EV_ABS)
        self.assertTrue(gui_support.pump_until(lambda: view.index == 1), "o primeiro passo é um só")
        self.assertTrue(gui_support.pump_until(lambda: view.index >= 5))
        self.pad(ecodes.ABS_HAT0Y, 0, ecodes.EV_ABS)
        stopped = view.index
        gui_support.pump(400)
        self.assertEqual(view.index, stopped)
        self.pad(self.d.button_mapping["dpad_up"], 1)
        self.assertTrue(gui_support.pump_until(lambda: view.index == 0, 5000))
        self.assertTrue(gui_support.pump_until(lambda: self.d.hold_source is None), "para na ponta")

    def test_perder_o_foco_para_a_repeticao(self):
        view = self.enter()
        self.pad(ecodes.ABS_HAT0Y, 1, ecodes.EV_ABS)
        self.d.on_window_focus_out()
        stopped = view.index
        gui_support.pump(700)
        self.assertEqual(view.index, stopped)

    def test_adicionar_grava_marca_e_o_cartao_aparece_ao_voltar(self):
        view = self.enter()
        self.key("right")
        self.key("edit")
        self.assertEqual([app["name"] for app in STORE.load()["applications"]], ["Um", "Dois", "Calc"])
        self.assertIn("Calc foi adicionado", view.status.get_text())
        self.assertEqual([row.mark.get_opacity() for row in view.rows[:2]], [1.0, 0.0])
        self.key("back")
        self.wait_mode("picker")
        self.assertEqual([card.app_name for card in self.d.app_buttons], ["Um", "Dois", "Calc"])
        self.assertEqual((self.d.selection, self.d.focus_target), (2, "apps"))

    def names(self):
        return [app["name"] for app in STORE.load()["applications"]]

    def test_y_em_quem_ja_esta_pergunta_e_o_segundo_y_retira(self):
        view = self.enter()
        self.d.running_app_indices, self.d.closing_app_indices = {0, 2}, {1}
        self.key("right")
        self.key("edit")
        self.key("edit")
        self.assertIn("Calc já está no menu rápido", view.status.get_text())
        self.assertEqual(self.names(), ["Um", "Dois", "Calc"], "o primeiro Y só pergunta")
        self.key("edit")
        self.assertIn("Calc foi retirado", view.status.get_text())
        self.assertEqual(self.names(), ["Um", "Dois"])
        self.assertEqual(view.rows[0].mark.get_opacity(), 0.0)
        self.assertEqual((self.d.running_app_indices, self.d.closing_app_indices), ({0}, set()), "o que saiu não conta")
        self.d.finish_app_close(2, True, False)         # um fechamento em curso termina depois: não há mais o cartão 2
        self.key("back")
        self.wait_mode("picker")
        self.assertEqual([card.app_name for card in self.d.app_buttons], ["Um", "Dois"])
        self.assertEqual((self.d.selection, self.d.focus_target), (1, "apps"))

    def test_retirar_um_cartao_nao_esquece_quais_estao_abertos(self):
        """O atalho próprio de um aplicativo aberto o traz para a frente; esquecido, abriria uma segunda cópia."""
        self.enter(apps=("Jogo", "Dois"))
        self.d.running_app_indices = {1}
        self.key("right")
        self.key("right")
        self.key("edit")
        self.key("edit")
        self.assertEqual(self.names(), ["Dois"])
        self.key("back")
        self.d.running_known = True             # aqui, a leitura dos processos está desligada
        with mock.patch.object(app_actions, "bring_to_front", return_value=True) as front:
            self.d.open_app_by_shortcut(0)
            gui_support.wait_app(self.d)
        self.assertEqual((front.call_count, self.launched), (1, []))

    def test_tecla_segurada_ou_no_meio_da_troca_de_telas_nao_abre_nada(self):
        self.enter(confirm=True)
        self.key("confirm", held=True)
        self.key("confirm")
        self.assertEqual(self.launched, [], "a tela está mudando")
        self.wait_mode("confirm")
        self.d.on_key_release(None, None)
        self.key("back", held=True)
        self.wait_mode("programs")
        self.key("back", held=True)
        self.assertEqual(self.d.mode, "programs", "é a repetição do Esc que saiu da confirmação")

    def test_segurar_esc_volta_uma_tela_so(self):
        self.enter()
        self.key("back", held=True)
        self.wait_mode("picker")
        self.key("back", held=True)
        self.assertFalse(self.d.closed)
        self.d.on_key_release(None, None)
        self.key("back")
        self.assertTrue(self.d.closed)

    def test_roda_do_mouse_sobre_as_categorias_e_os_programas(self):
        view = self.enter()

        def wheel(widget, button):
            x, y = widget.translate_coordinates(self.d.window, widget.get_allocated_width() // 2,
                                                widget.get_allocated_height() // 2)
            _ok, left, top = self.d.window.get_window().get_origin()
            subprocess.run(["xdotool", "mousemove", str(left + x), str(top + y), "click", str(button)], check=True)
        wheel(view.rows[0], 5)                  # com o ponteiro escondido, o primeiro uso do mouse só o mostra
        gui_support.pump(200)
        self.assertEqual(view.index, 0)
        wheel(view.rows[0], 5)
        self.assertTrue(gui_support.pump_until(lambda: view.index == 1), "sobre os programas")
        wheel(view.cells[0], 5)
        self.assertTrue(gui_support.pump_until(lambda: view.category_index == 1), "sobre as categorias")

    def test_roda_suave_do_mouse_anda_a_cada_passo_inteiro(self):
        """Num mouse de verdade, a área rolável recebe a roda em frações, e não como cima e baixo."""
        view = self.enter()

        def smooth(delta):
            event = Gdk.Event.new(Gdk.EventType.SCROLL)
            event.window = view.rail.get_window()
            event.direction, event.delta_x, event.delta_y = Gdk.ScrollDirection.SMOOTH, 0.0, delta
            event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
            Gtk.main_do_event(event)
            return view.category_index
        self.assertEqual([smooth(delta) for delta in (1.0, 0.5, 0.5, -1.0)], [1, 1, 2, 1])

    def test_comando_do_desktop_e_lido_como_o_sistema_le(self):
        """Entre aspas, o .desktop escreve `$` como `\\$`; quem entrega ao programa tira a barra."""
        folder = tempfile.mkdtemp()
        path = f"{folder}/portatil.desktop"
        with open(path, "w", encoding="utf-8") as file:
            file.write('[Desktop Entry]\nType=Application\nName=Portátil\nIcon=meu-icone\n'
                       'Exec=sh -c "\\\\$HOME/run.sh" dummy %k %i %c %U\n')
        program = installed_programs._program(Gio.DesktopAppInfo.new_from_filename(path))
        self.assertEqual(shlex.split(program.app["command"]),
                         ["sh", "-c", "$HOME/run.sh", "dummy", path, "--icon", "meu-icone", "Portátil"])

    def test_mudar_de_programa_ou_esperar_desiste_de_retirar(self):
        view = self.enter()
        self.key("right")
        self.key("edit")
        self.key("edit")
        self.key("down")
        self.assertEqual(view.status.get_text(), "2 / 2", "a pergunta sai com o programa")
        self.key("up")
        self.key("edit")
        self.assertEqual(len(self.names()), 3, "pergunta de novo")
        self.assertTrue(gui_support.pump_until(lambda: view.status.get_text() == "1 / 2", 6000))
        self.key("edit")
        self.assertEqual(len(self.names()), 3)

    def test_segurar_y_no_teclado_vale_por_um(self):
        self.enter()
        self.key("right")
        for _repeat in range(5):
            self.key("edit", held=True)
        self.assertEqual(self.names(), ["Um", "Dois", "Calc"])

    def test_retirar_um_cartao_configurado_por_voce_mantem_o_resto(self):
        """O cartão pode ter outro nome e outros argumentos; a pergunta usa o nome dele."""
        view = self.enter(apps=("Jogo", "Dois"))
        self.key("right")
        self.key("right")
        self.d.selection = 1
        self.d.remember_card()
        self.key("edit")
        self.assertIn("Jogo já está", view.status.get_text())
        with mock.patch.object(STORE, "update", side_effect=OSError("disco cheio")):
            self.key("edit")
        self.assertIn("Não foi possível salvar", view.status.get_text())
        self.assertEqual(len(self.d.apps), 2)
        self.key("edit")
        self.key("edit")
        self.assertEqual(self.names(), ["Dois"])
        self.assertEqual(STORE.load()["default_application"], "Dois")
        self.key("back")
        self.wait_mode("picker")
        self.assertEqual(self.d.selection, 0)

    def test_retirar_o_ultimo_deixa_o_menu_rapido_vazio(self):
        self.enter(apps=("Jogo",))
        self.key("right")
        self.key("right")
        self.key("edit")
        self.key("edit")
        self.assertEqual(self.names(), [])
        self.key("back")
        self.wait_mode("picker")
        self.assertEqual(self.d.app_buttons, [])

    def test_toque_rapido_no_analogico_vale_mesmo_ja_solto(self):
        """O empurrão é tratado alguns milissegundos depois da leitura: a posição daquele instante já pode ser o centro."""
        view = self.enter()
        values = {ecodes.ABS_X: 0.1, ecodes.ABS_Y: 0.0}
        self.d.reader = mock.Mock(axis_values=lambda: values)
        self.d.process_event(types.SimpleNamespace(type=ecodes.EV_ABS, code=ecodes.ABS_Y, value=255, path="", transition=1,
                                                   normalized=1.0))
        gui_support.pump(30)
        self.assertEqual(view.index, 1)

    def test_o_destaque_nao_espera_a_animacao_do_tema(self):
        """O Mint-Y anima o botão sob o ponteiro."""
        theme = Gtk.CssProvider()
        theme.load_from_data(b"button, button.flat, button.flat:hover { transition: all 5s linear; }")
        screen = Gdk.Screen.get_default()
        Gtk.StyleContext.add_provider_for_screen(screen, theme, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.addCleanup(Gtk.StyleContext.remove_provider_for_screen, screen, theme)
        view = self.enter()

        def color(row):
            x, y = row.translate_coordinates(self.d.window, 20, 5)
            return Gdk.pixbuf_get_from_window(self.d.window.get_window(), x, y, 1, 1).get_pixels()[:3]
        gui_support.pump(300)
        lit, unlit = color(view.rows[0]), color(view.rows[1])
        self.assertNotEqual(lit, unlit)
        self.key("down")
        self.assertTrue(gui_support.pump_until(lambda: (color(view.rows[1]), color(view.rows[0])) == (lit, unlit), 1000))

    def test_falha_ao_gravar_avisa_e_nao_adiciona(self):
        view = self.enter()
        with mock.patch.object(STORE, "update", side_effect=OSError("disco cheio")):
            self.key("edit")
        self.assertIn("Não foi possível salvar", view.status.get_text())
        self.assertEqual(len(self.d.apps), 2)

    def test_ida_e_volta_guarda_o_cartao_e_o_programa(self):
        self.open()
        self.key("right")
        view = self.visit()
        self.key("right")
        self.key("down")
        self.key("back")
        self.assertEqual((self.d.mode, self.d.focus_target, self.d.selection), ("picker", "apps", 1))
        self.show_programs()
        self.assertIs(self.d.programs_view, view)
        self.assertEqual((view.category.name, view.selected.name), ("Escritório", "Writer"))

    def test_quem_so_passa_pela_aba_nao_le_o_menu_e_a_leitura_e_uma_so(self):
        with mock.patch.object(programs, "read_menu", mock.Mock(side_effect=menu)) as read:
            self.open()
            with mock.patch.object(self.d, "_ask_windows", lambda *_args: None):
                for step in (1, -1, -1):
                    self.d.change_tab(step)
                gui_support.pump(200)
                read.assert_not_called()
                self.key("back")
                self.visit()
                self.key("back")
                self.visit()
            read.assert_called_once()

    def test_cima_na_primeira_linha_leva_aos_botoes_do_canto(self):
        view = self.enter()
        self.key("down")
        self.key("up")
        self.assertEqual(self.d.focus_target, "apps")
        self.key("up")
        self.assertEqual(self.d.focus_target, "bluetooth")
        self.assertTrue(view.get_style_context().has_class("away"))
        self.key("edit")
        self.assertEqual(self.names(), ["Um", "Dois"], "a seleção não está no programa")
        self.key("down")
        self.assertEqual((self.d.focus_target, view.index), ("apps", 0))
        self.key("down")
        for _repeat in range(5):
            self.key("up", held=True)
        self.assertEqual((self.d.focus_target, view.index), ("apps", 0), "segurar para na primeira")

    def test_com_categorias_y_pergunta_em_qual(self):
        self.open(categories=("Jogos", "Vazia"), apps=("Um", "Dois"))
        self.d.choose_category(3)
        self.visit()
        self.key("right")
        self.key("edit")
        self.wait_mode("choose-category")
        self.assertEqual(self.d.choice_rail.index, 2, "a que estava aberta no menu rápido")
        self.d.change_tab(1)
        self.assertEqual(self.d.mode, "choose-category")
        self.key("left")
        self.key("confirm")
        self.wait_mode("programs")
        view = self.d.programs_view
        self.assertEqual(view.selected.name, "Calc", "de volta ao mesmo programa")
        self.assertIn("Calc foi adicionado ao menu rápido, em Jogos", view.status.get_text())
        self.assertEqual([(app["name"], app["tab"]) for app in STORE.load()["applications"]],
                         [("Um", ""), ("Dois", ""), ("Calc", "c0")])
        self.key("back")
        self.assertEqual((self.d.category.name, self.d.apps[self.d.selection]["name"], self.d.focus_target),
                         ("Jogos", "Calc", "apps"))

    def test_desistir_na_pergunta_nao_adiciona_e_clicar_adiciona(self):
        self.enter(categories=("Jogos",))
        self.key("edit")
        self.wait_mode("choose-category")
        self.key("back")
        self.wait_mode("programs")
        self.assertEqual(self.names(), ["Um", "Dois"])
        self.key("edit")
        self.wait_mode("choose-category")
        self.d.choice_rail.cells[1].clicked()
        self.wait_mode("programs")
        self.assertEqual((len(self.names()), STORE.load()["applications"][-1]["tab"]), (3, "c0"))

    def after_other_window(self):
        """Fechada outra janela (o editor, o Bluetooth), nada mudou nos cartões."""
        self.d.app_editor_process = types.SimpleNamespace(returncode=0, poll=lambda: 0)
        self.d.app_editor_active, self.d.app_editor_name = True, None
        self.d._poll_app_editor()
        gui_support.pump(50)
        self.d.window_has_focus = True

    def test_depois_de_outra_janela_o_aviso_de_adicionado_aparece(self):
        self.enter(categories=("Jogos",))
        self.after_other_window()
        self.key("right")
        self.key("edit")
        self.wait_mode("choose-category")
        self.key("confirm")
        self.wait_mode("programs")
        self.assertTrue(gui_support.pump_until(lambda: self.d.programs_view is not None))
        self.assertIn("Calc foi adicionado ao menu rápido", self.d.programs_view.status.get_text())
        self.assertEqual(self.d.programs_message, "")

    def test_depois_de_outra_janela_a_aba_mostra_o_programa_recem_instalado(self):
        self.enter()
        self.key("right")
        self.key("back")
        self.after_other_window()
        new = catalog.Program("n", catalog.quick_menu_app("Aaa Novo", "/bin/novo"))
        with mock.patch.object(programs, "read_menu", lambda: [
                catalog.Category(each.id, each.name, each.icon, [new, *each.programs]) if each.id == "Office" else each
                for each in menu()]):
            self.show_programs()
            self.assertTrue(gui_support.pump_until(lambda: self.d.programs_view is not None))
        view = self.d.programs_view
        self.assertEqual((view.category.name, view.category.programs[0].name), ("Escritório", "Aaa Novo"))
        self.assertTrue(gui_support.pump_until(view.get_mapped))
        self.assertEqual(len(self.d.programs_holder.get_children()), 1)

    def test_abrir_sem_confirmacao(self):
        self.enter()
        self.key("right")
        self.key("confirm")
        self.assertEqual(self.launched, ["Calc"])
        self.assertTrue(self.d.closed)

    def test_nao_na_confirmacao_volta_ao_mesmo_programa(self):
        self.enter(confirm=True)
        self.key("right")
        self.key("down")
        self.key("confirm")
        self.wait_mode("confirm")
        self.assertEqual(self.d.current_app["name"], "Writer")
        self.key("back")
        self.wait_mode("programs")
        self.assertEqual(self.d.programs_view.selected.name, "Writer")
        self.key("confirm")
        self.wait_mode("confirm")
        self.key("confirm")
        self.assertEqual(self.launched, ["Writer"])

    def test_o_que_ja_esta_aberto_vem_para_a_frente(self):
        fronted = []
        with mock.patch.object(processes, "is_application_running", lambda _app: True), \
                mock.patch.object(app_actions, "bring_to_front", lambda app, **_k: fronted.append(app["name"]) or True):
            view = self.enter()
            self.key("right")
            self.key("right")
            self.assertEqual(view.selected.name, "Jogo")
            self.key("confirm")
        self.assertEqual((fronted, self.launched, self.d.closed), (["Jogo"], [], True))

    def test_programa_que_divide_o_executavel_com_outro_abre_sempre(self):
        with mock.patch.object(processes, "is_application_running", lambda _app: True):
            view = self.enter()
            self.assertTrue(view.selected.shared, view.selected.name)
            self.key("confirm")
        self.assertEqual(self.launched, ["Calc"])

    def test_clique_do_mouse(self):
        view = self.enter()
        view.cells[2].clicked()
        self.assertEqual(view.category.name, "Jogos")
        view.rows[3].clicked()
        self.assertEqual(self.launched, [], "linha vazia não faz nada")
        view.rows[0].clicked()
        gui_support.wait_app(self.d)
        self.assertEqual(self.launched, ["Jogo"])

    def test_menu_rapido_vazio_adiciona_o_primeiro(self):
        self.enter(apps=())
        self.key("edit")
        self.key("back")
        self.wait_mode("picker")
        self.assertEqual((len(self.d.app_buttons), self.d.focus_target), (1, "apps"))

    def test_nenhum_programa_instalado(self):
        with mock.patch.object(programs, "read_menu", list):
            view = self.enter()
        for name in ("down", "right", "confirm", "edit"):
            self.key(name)
        self.assertIn("Nenhum aplicativo", view.status.get_text())
        self.key("back")
        self.wait_mode("picker")

    def test_cada_acao_tem_um_som_e_nada_soa_onde_nada_mudou(self):
        self.open(confirm=True)
        heard = record_sounds(self)
        self.visit()
        self.assertEqual(heard(), ["tab"])
        for name, expected in (("up", ["item_up"]), ("down", ["item_down"]), ("left", []), ("right", ["item_side"]), ("down", ["item_down"]), ("up", ["item_up"]),
                               ("edit", ["check_on"]), ("edit", ["select"]), ("edit", ["check_off"])):
            self.key(name)
            self.assertEqual(heard(), expected, name)
        with mock.patch.object(STORE, "update", side_effect=OSError("disco cheio")):
            self.key("edit")
        self.assertEqual(heard(), ["error"])
        self.key("confirm")
        self.wait_mode("confirm")
        self.assertEqual(heard(), ["select"])
        self.key("back")
        self.wait_mode("programs")
        self.assertEqual(heard(), ["back"], "remontar a tela no mesmo lugar não soa")
        self.key("back")
        self.wait_mode("picker")
        self.assertEqual(heard(), ["back"])

    def test_sons_pelo_mouse(self):
        view = self.enter()
        heard = record_sounds(self)
        view.cells[0].clicked()
        self.assertEqual(heard(), ["select"], "a categoria é um item, e não um botão")
        view.cells[next(i for i, category in enumerate(view.categories) if len(category.programs) == 1)].clicked()
        heard()
        view.rows[3].clicked()
        self.assertEqual(heard(), [], "linha vazia")
        view.rows[0].clicked()
        gui_support.wait_app(self.d)
        self.assertEqual(heard(), ["app_open"])
