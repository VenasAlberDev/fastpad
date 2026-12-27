"""Barra de abas do Launcher: LB/RB, teclado e mouse, e abas acrescentadas."""
import unittest
from unittest import mock

import gui_support

gui_support.bootstrap()

from launcher_tabs_support import A, B, LB, RB, Y, APPS, Finished, TabsCase  # noqa: E402
from ui.gtk import Gdk, Gtk  # noqa: E402
from ui.launcher import screen as screen_module  # noqa: E402


class Example(screen_module.Screen):
    """Uma tela que não é de aplicativos: o que se pode acrescentar à barra."""
    id, icon = "exemplo", "alarm"

    def __init__(self, launcher):
        super().__init__(launcher)
        self.seen, self.used = [], set()

    def title(self):
        return "Exemplo"

    def build(self):
        self.widget = Gtk.Label(label="conteúdo")
        return self.widget

    def set_focused(self, focused):
        self.seen.append(("foco", focused))

    def hidden(self):
        self.seen.append("escondida")

    def move(self, direction):
        self.seen.append(direction)
        return direction in self.used

    def perform(self, action):
        self.seen.append(action)
        return action in self.used

    def hint(self, _mode):
        return "legenda própria"


class Tabs(TabsCase):
    def press_key(self, dialog, name):
        event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        event.keyval = Gdk.keyval_from_name(name)
        used = dialog.on_key(None, event)
        dialog.on_key_release(None, event)
        return used

    def test_lb_e_rb_param_nas_pontas_e_a_barra_fica_parada(self):
        dialog = self.make()
        bar, seen, places = dialog.tab_bar, [], set()
        for code in (LB, LB, LB, RB, RB, RB, RB, RB):
            self.tap(dialog, code)
            seen.append((bar.current_title, dialog.mode))
            places.add((bar.get_allocation().x, *(each.get_allocation().x for each in bar.keys)))
        self.assertEqual(seen, [("Tela e som", "levels"), ("Janelas", "windows"), ("Janelas", "windows"), ("Tela e som", "levels"), ("Menu rápido", "picker"),
                                ("Todos os aplicativos", "programs"), ("Uso do sistema", "usage"), ("Uso do sistema", "usage")])
        self.assertIs(dialog.tab_bar, bar)
        self.assertEqual(len(places), 1, "nem a barra nem LB e RB saem do lugar")
        self.assertEqual([b.get_style_context().has_class("current") for b in bar.buttons], [False, False, False, False, True])

    def test_a_barra_so_tem_icones_e_o_nome_fica_na_dica_do_mouse(self):
        dialog = self.make(mode="keyboard")
        def labels(widget):
            if isinstance(widget, Gtk.Label):
                return [widget.get_text()]
            return [text for child in widget.get_children() for text in labels(child)] if isinstance(widget, Gtk.Container) else []
        self.assertEqual([labels(button) for button in dialog.tab_bar.buttons], [[], [], [], [], []])
        self.assertEqual(len({button.get_allocated_width() for button in dialog.tab_bar.buttons}), 1)
        self.assertEqual([button.get_tooltip_text() for button in dialog.tab_bar.buttons],
                         ["Janelas", "Tela e som", "Menu rápido", "Todos os aplicativos", "Uso do sistema"])

    def test_a_barra_tem_fundo_diferente_do_da_janela(self):
        dialog = self.make()
        background = lambda widget: widget.get_style_context().get_background_color(Gtk.StateFlags.NORMAL)  # noqa: E731
        bar, current = background(dialog.tab_bar), background(dialog.tab_bar.buttons[2])
        self.assertEqual(bar.alpha, 1)
        self.assertFalse(bar.equal(background(dialog.window)))
        self.assertFalse(bar.equal(current), "a aba atual continua visível sobre a barra")

    def test_a_barra_aparece_mesmo_sem_categorias(self):
        dialog = self.make(launcher_tabs=[])
        self.assertEqual(len(dialog.tab_bar.buttons), 5)
        self.assertIsNone(dialog.category_rail)

    def test_b_volta_ao_menu_rapido_e_so_nele_sai(self):
        for way, side in ((lambda: self.tap(dialog, B), LB), (lambda: self.press_key(dialog, "Escape"), RB)):
            dialog = self.make()
            self.tap(dialog, side)
            self.assertNotEqual(dialog.mode, "picker")
            way()
            self.assertEqual((dialog.closed, dialog.mode), (False, "picker"))
            way()
            self.assertTrue(dialog.closed)

    def test_nos_botoes_do_canto_confirmar_vale_o_mesmo_em_todas(self):
        for steps in ((), (LB,), (LB, LB), (RB,), (RB, RB)):
            dialog = self.make(launcher_tabs=[])
            opened = []
            dialog.open_settings = lambda *_args: opened.append(dialog.mode)
            for code in steps:
                self.tap(dialog, code)
            for direction in ("up", "right"):
                dialog.move_toward(direction)
            self.assertEqual(dialog.focus_target, "settings")
            self.tap(dialog, A)
            dialog.move_toward("down")
            self.assertEqual(dialog.focus_target, "apps")
            self.tap(dialog, 314)                       # SELECT, de qualquer lugar da aba
            self.assertTrue(gui_support.pump_until(lambda: len(opened) == 2))

    def test_teclado_e_mouse(self):
        dialog = self.make(mode="keyboard")
        self.assertEqual([each.get_text() for each in dialog.tab_bar.keys], ["PGUP", "PGDN"])
        self.assertTrue(self.press_key(dialog, "Page_Down"))
        self.assertEqual(dialog.mode, "programs")
        dialog.tab_bar.buttons[2].clicked()
        self.assertEqual(dialog.mode, "picker")
        self.tap(dialog, RB)
        self.assertEqual([each.get_text() for each in dialog.tab_bar.keys], ["LB", "RB"], "agora no modo controle")

    def test_na_confirmacao_nao_ha_abas(self):
        dialog = self.make(default_application="Série")
        self.tap(dialog, A)
        self.settled(dialog, "confirm")
        self.tap(dialog, RB)
        self.assertEqual(dialog.mode, "confirm")
        self.tap(dialog, B)
        self.settled(dialog, "picker")
        self.assertEqual(self.place(dialog), ("Todos", "Série", "apps"))

    def test_lb_de_um_atalho_so_troca_ao_soltar_sozinho(self):
        apps = [*APPS[:3], {**APPS[3], "shortcut_buttons": [LB, A]}]
        dialog = self.make(applications=apps)
        self.tap(dialog, RB)
        self.send(dialog, LB)
        gui_support.pump(100)
        self.assertEqual(dialog.mode, "programs", "ainda pode ser o atalho")
        self.send(dialog, LB, 0)
        gui_support.pump(100)
        self.assertEqual(dialog.mode, "picker")
        self.tap(dialog, RB)
        opened = []
        dialog.open_app_by_shortcut = lambda index: opened.append(dialog.apps[index]["name"])
        self.tap(dialog, LB, A)
        self.assertEqual((opened, dialog.mode), (["Série"], "programs"))

    def test_atalho_em_outra_aba_confere_se_o_aplicativo_ainda_esta_aberto(self):
        """Fechado pela aba Janelas, ele ainda consta como aberto no menu rápido: trazê-lo para a frente não faria nada."""
        dialog = self.make(applications=[*APPS[:3], {**APPS[3], "shortcut_buttons": [LB, A]}])
        dialog.running_app_indices = {3}
        self.tap(dialog, RB)
        with mock.patch("system.processes.is_application_running", lambda _app: False), \
                mock.patch.object(dialog, "launch") as launch:
            self.tap(dialog, LB, A)
            gui_support.wait_app(dialog)
        launch.assert_called_once()

    def test_editor_fechado_nao_tira_da_aba_em_uso(self):
        dialog = self.make()
        self.tap(dialog, LB)
        with mock.patch("ui.launcher.app_editor.instance.start", lambda _command: Finished()):
            dialog.open_bluetooth()
        self.tap(dialog, RB)
        self.assertEqual(dialog.mode, "levels", "com outra janela por cima, nada troca")
        self.assertTrue(gui_support.pump_until(lambda: not dialog.app_editor_active))
        self.assertEqual(dialog.mode, "levels")

    def test_aba_acrescentada_recebe_direcoes_e_botoes(self):
        dialog = self.make(screens=[screen_module.QuickMenu, Example], launcher_tabs=[])
        self.assertEqual(len(dialog.tab_bar.buttons), 2)
        self.tap(dialog, RB)
        screen = dialog.screen
        self.assertTrue(screen.widget.get_mapped())
        self.assertEqual((dialog.tab_bar.current_title, dialog.hint_label.get_text(), self.shown(dialog)),
                         ("Exemplo", "legenda própria", []))
        screen.used = {"up", "confirm", "back", "edit"}
        screen.seen.clear()
        dialog.move_toward("up")
        self.tap(dialog, A)
        self.tap(dialog, Y)
        self.tap(dialog, B)
        self.assertEqual((screen.seen, dialog.closed), (["up", "confirm", "edit", "back"], False))
        screen.used = set()
        dialog.move_toward("up")
        self.assertEqual((dialog.focus_target, screen.seen[-1]), ("bluetooth", ("foco", False)))
        dialog.move_toward("down")
        self.assertEqual((dialog.focus_target, screen.seen[-1]), ("apps", ("foco", True)))
        self.tap(dialog, LB)
        self.assertIn("escondida", screen.seen)
        self.assertEqual(self.shown(dialog)[0], "Um")

    def test_tudo_cabe_na_janela_normal_e_na_minima(self):
        for size in ((900, 550), (640, 400)):
            dialog = self.make(size=size)
            real = lambda: (dialog.window.get_allocated_width(), dialog.window.get_allocated_height())  # noqa: E731
            sizes = [real()]
            for code in (LB, LB, RB, RB, RB, RB):
                self.tap(dialog, code)
                gui_support.pump(250)
                sizes.append(real())
            self.assertEqual(sizes, [size] * 7)
            bar, corner = dialog.tab_bar, dialog.bluetooth_button
            right = bar.translate_coordinates(dialog.window, 0, 0)[0] + bar.get_allocated_width()
            self.assertLessEqual(right, corner.translate_coordinates(dialog.window, 0, 0)[0])
            dialog.close()


if __name__ == "__main__":
    unittest.main()
