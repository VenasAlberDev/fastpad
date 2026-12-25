"""Seção "Categorias do menu rápido": criar, editar, ordenar, ocultar, remover, e a categoria de cada aplicativo."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from ui.config import devices_section, categories_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.gtk import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
LAUNCHERS = {"id": "launchers", "name": "Launchers", "icon": "input-gaming"}
CATEGORIES = [{"id": "g", "name": "Jogos", "icon": "alarm"}, {"id": "v", "name": "Vídeos", "icon": ""}]


class CategoriesSection(unittest.TestCase):
    def open(self, **config):
        devices_section.scan_connected_gamepads = lambda: []
        write_config({**sample_config(), **config})
        editor = cg.Editor()
        self.addCleanup(editor.win.destroy)
        gui_support.wait_shown(editor.win)
        return editor

    def two(self):
        apps = [{**app, "tab": tab} for app, tab in zip(sample_config()["applications"], ("v", "g"))]
        return self.open(launcher_tabs=[LAUNCHERS, *CATEGORIES], applications=apps)

    def rows(self, editor):
        """As linhas na ordem da tela, de cima para baixo."""
        gui_support.pump(60)
        return sorted(editor.category_table.rows, key=lambda row: row.get_allocation().y)

    def row(self, editor, name):
        return next(row for row in self.rows(editor) if row.name == name)

    def counts(self, editor):
        return [row.count_label.get_text() for row in self.rows(editor)]

    def answer(self, response):
        patch = mock.patch.object(categories_section.MessageDialog, "ask", lambda _dialog: response)
        patch.start()
        self.addCleanup(patch.stop)

    def saved(self, editor):
        self.assertTrue(editor.persist_changes())
        data = STORE.load()
        return [(tab["name"], tab["icon"]) for tab in data["launcher_tabs"] if tab != LAUNCHERS], [app["tab"] for app in data["applications"]]

    def test_salvar_sem_mexer_guarda_as_categorias(self):
        editor = self.two()
        editor.confirm.set_active(not editor.confirm.get_active())
        self.assertEqual(self.saved(editor), ([("Jogos", "alarm"), ("Vídeos", "")], ["v", "g"]))
        self.assertEqual(self.counts(editor), ["2", "0", "1", "1"])

    def test_criar_a_primeira_e_por_um_aplicativo_nela(self):
        editor = self.open()
        self.assertEqual(editor.category_table.created, [])
        self.assertEqual(editor.build_category_choice({}).items, [], "sem nenhuma não há o que escolher")
        editor.category_dialog = lambda _name, _icon: {"name": "Jogos", "icon": "alarm"}
        editor.category_table.add_button.clicked()
        new = self.row(editor, "Jogos").identifier
        choice = editor.build_category_choice(editor._app_details(1))
        self.assertEqual((choice.items, choice.get_active()), (["Sem categoria", "Jogos"], 0))
        shown = editor.build_app_dialog(("Heroic", "heroic", ""), editor._app_details(0))
        self.addCleanup(shown.destroy)
        self.assertIn(shown.app_dialog_parts["category"], shown.app_dialog_parts["widgets"])

        def choose_and_save(dialog):
            dialog.app_dialog_parts["category"].choose(1)
            return Gtk.ResponseType.OK
        editor.view.set_cursor(Gtk.TreePath.new_from_indices([0]))
        with mock.patch("ui.config.app_dialog.Dialog.run", choose_and_save):
            editor.edit_app()
        self.assertEqual(self.counts(editor), ["2", "1"])
        self.assertEqual(self.saved(editor), ([("Jogos", "alarm")], [new, ""]))

    def test_sem_nenhuma_so_ha_o_botao_de_adicionar(self):
        editor = self.open()
        table = editor.category_table
        editor._focus(editor.default_combo)
        editor.navigate_focus("down")
        self.assertIs(editor.win.get_focus(), table.add_button)
        self.assertEqual([row.get_mapped() for row in table.rows], [False], "nada há a ocultar nem a ordenar")
        editor.category_dialog = lambda _name, _icon: {"name": "Jogos", "icon": ""}
        table.add_button.clicked()
        self.assertTrue(gui_support.pump_until(lambda: all(row.get_mapped() for row in table.rows)))
        self.answer(Gtk.ResponseType.OK)
        self.row(editor, "Jogos").remove.grab_focus()
        editor.activate_focused()
        self.assertIs(editor.win.get_focus(), table.add_button, "a tabela que tinha o foco saiu da tela")
        self.assertFalse(table.rows[0].get_mapped())

    def test_editar_o_aplicativo_sem_mexer_na_categoria(self):
        editor = self.two()
        editor.view.set_cursor(Gtk.TreePath.new_from_indices([0]))
        with mock.patch("ui.config.app_dialog.Dialog.run", lambda _dialog: Gtk.ResponseType.OK):
            editor.edit_app()
        self.assertEqual(self.saved(editor)[1], ["v", "g"])

    def test_ordenar_com_o_foco_acompanhando_e_as_setas_so_onde_servem(self):
        editor = self.open(launcher_tabs=[LAUNCHERS, *CATEGORIES, {"id": "x", "name": "Outra", "icon": ""}])
        arrows = lambda: [(row.up.get_sensitive(), row.down.get_sensitive()) for row in self.rows(editor)[1:]]    # noqa: E731
        self.assertTrue(all(row.up.get_mapped() and row.down.get_mapped() for row in self.rows(editor)[1:]), "as duas em toda linha")
        ends = [(False, True), (True, True), (True, True), (True, False)]
        self.assertEqual(arrows(), ends)
        moved = self.row(editor, "Outra")
        moved.up.grab_focus()
        editor.activate_focused()
        self.assertEqual([row.name for row in self.rows(editor)], ["Todos", "Launchers", "Jogos", "Outra", "Vídeos"])
        self.assertIs(editor.win.get_focus(), moved.up, "para apertar de novo")
        editor.activate_focused()
        editor.activate_focused()
        self.assertEqual([row.name for row in self.rows(editor)], ["Todos", "Outra", "Launchers", "Jogos", "Vídeos"])
        self.assertIs(editor.win.get_focus(), moved.down, "a seta para cima foi desativada")
        self.assertEqual(arrows(), ends)
        self.assertFalse(editor.category_table.move(moved, -1), "não passa de Todos")
        self.assertEqual([name for name, _icon in self.saved(editor)[0]], ["Outra", "Jogos", "Vídeos"])

    def test_depois_de_mover_a_linha_cima_continua_levando_para_cima(self):
        editor = self.open(launcher_tabs=[LAUNCHERS, *CATEGORIES, {"id": "x", "name": "Outra", "icon": ""}])
        self.row(editor, "Jogos").up.grab_focus()
        editor.focus_navigator.move(editor.win, "down")
        videos = self.row(editor, "Vídeos")
        self.assertIs(editor.win.get_focus(), videos.up)
        editor.activate_focused()
        self.assertEqual([row.name for row in self.rows(editor)], ["Todos", "Launchers", "Vídeos", "Jogos", "Outra"])
        editor.focus_navigator.move(editor.win, "up")
        self.assertIs(editor.category_table.focused_row(), self.row(editor, "Launchers"))

    def test_a_linha_movida_desliza_ate_o_lugar_novo(self):
        editor = self.open(launcher_tabs=[LAUNCHERS, *CATEGORIES])
        body = editor.category_table.body
        _all, first, second, third = self.rows(editor)
        height = first.get_allocated_height()
        third.up.clicked()
        self.assertEqual(editor.category_table.rows[2], third, "a ordem já vale, sem esperar a animação")
        self.assertEqual((body.offset(third), body.offset(second), body.offset(first)), (height, -height, 0), "parte de onde estava")
        self.assertTrue(gui_support.pump_until(lambda: 0 < body.offset(third) < height), "passa pelo meio do caminho")
        middle = body.offset(third)
        third.up.clicked()
        self.assertAlmostEqual(body.offset(third), middle + height, delta=1, msg="outra troca continua de onde está")
        self.assertTrue(gui_support.pump_until(lambda: body.tick is None))
        self.assertEqual(([body.offset(row) for row in body.get_children()], body.moving), ([0, 0, 0, 0], None))
        self.assertEqual([row.name for row in self.rows(editor)], ["Todos", "Vídeos", "Launchers", "Jogos"])

    def test_mover_para_fora_da_vista_rola_sem_salto(self):
        many = [{"id": f"c{n}", "name": f"C{n}", "icon": ""} for n in range(9)]
        editor = self.open(launcher_tabs=many)
        table, body = editor.category_table, editor.category_table.body
        self.rows(editor)
        row = table.rows[4]             # a última das cinco à vista
        seen = lambda each: each.get_allocation().y + body.offset(each) - table.scroller.get_vadjustment().get_value()   # noqa: E731
        before = seen(row)
        row.down.clicked()
        self.assertGreater(table.scroller.get_vadjustment().get_value(), 0)
        self.assertTrue(gui_support.pump_until(lambda: 0 < body.progress < 1))
        self.assertAlmostEqual(seen(row), before, delta=2, msg="ela fica no lugar, e as outras passam")
        self.assertTrue(gui_support.pump_until(lambda: body.tick is None))
        self.assertAlmostEqual(seen(row), before, delta=2, msg="inteira à vista no fim")

    def test_remover_no_meio_do_deslizar(self):
        editor = self.open(launcher_tabs=[LAUNCHERS, *CATEGORIES])
        self.answer(Gtk.ResponseType.OK)
        row = self.row(editor, "Jogos")
        row.down.clicked()
        row.remove.clicked()
        self.assertEqual([each.name for each in self.rows(editor)], ["Todos", "Launchers", "Vídeos"])
        self.assertIsNone(editor.category_table.body.tick)

    def test_nomes_alinhados_e_setas_encostadas(self):
        editor = self.open(launcher_tabs=[LAUNCHERS, *CATEGORIES])
        rows = self.rows(editor)
        left = lambda widget: widget.translate_coordinates(editor.category_table, 0, 0)[0]    # noqa: E731
        self.assertEqual(len({left(row.name_label) for row in rows}), 1, "Todos não tem o botão de editar, mas tem o lugar dele")
        middle = rows[2]
        gap = left(middle.down) - left(middle.up) - middle.up.get_allocated_width()
        self.assertTrue(0 <= gap <= 2, gap)
        self.assertEqual(len({(left(row.up), left(row.down)) for row in rows[1:]}), 1, "as setas ficam em coluna")

    def test_com_uma_so_criada_as_setas_ficam_desativadas(self):
        editor = self.open(launcher_tabs=CATEGORIES)
        self.answer(Gtk.ResponseType.OK)
        self.row(editor, "Vídeos").down.clicked()
        last = self.row(editor, "Jogos")
        self.row(editor, "Vídeos").up.grab_focus()
        self.row(editor, "Jogos").remove.clicked()
        only = self.row(editor, "Vídeos")
        self.assertNotIn(last, editor.category_table.rows)
        self.assertEqual((only.up.get_sensitive(), only.down.get_sensitive()), (False, False))
        self.assertIs(editor.win.get_focus(), only.edit)

    def test_remover_pergunta_e_guarda_os_aplicativos(self):
        editor = self.two()
        self.row(editor, "Jogos").remove.grab_focus()
        self.answer(Gtk.ResponseType.CANCEL)
        editor.activate_focused()
        self.assertEqual(len(editor.category_table.created), 3)
        self.answer(Gtk.ResponseType.OK)
        editor.activate_focused()
        self.assertEqual(self.saved(editor), ([("Vídeos", "")], ["v", ""]), "os dela ficam sem categoria, em Launchers")
        self.assertIs(editor.win.get_focus(), self.row(editor, "Vídeos").remove, "o próximo A age sobre a vizinha")
        editor.activate_focused()
        self.assertEqual(self.saved(editor), ([], ["", ""]))
        self.assertEqual(self.counts(editor), ["2", "2"])
        self.row(editor, "Launchers").remove.clicked()
        self.assertEqual(STORE.load()["launcher_tabs"], [LAUNCHERS])
        self.assertTrue(editor.persist_changes())
        self.assertEqual(STORE.load()["launcher_tabs"], [], "a última também sai")

    def test_launchers_se_edita_se_ordena_e_se_apaga_sem_voltar(self):
        editor = self.two()
        editor.category_dialog = lambda name, _icon: {"name": name + " de jogos", "icon": "alarm"}
        row = self.row(editor, "Launchers")
        row.edit.clicked()
        row.down.clicked()
        self.assertEqual([each.name for each in self.rows(editor)], ["Todos", "Jogos", "Launchers de jogos", "Vídeos"])
        self.assertEqual(editor.build_category_choice(editor._app_details(0)).items, ["Jogos", "Launchers de jogos", "Vídeos"])
        self.answer(Gtk.ResponseType.OK)
        row.remove.clicked()
        self.assertEqual(self.saved(editor), ([("Jogos", "alarm"), ("Vídeos", "")], ["v", "g"]))
        self.assertEqual(editor.build_category_choice({}).items, ["Sem categoria", "Jogos", "Vídeos"])
        again = cg.Editor()
        self.addCleanup(again.win.destroy)
        self.assertEqual([each.name for each in again.category_table.rows], ["Todos", "Jogos", "Vídeos"])

    def test_aplicativo_sem_categoria_mostra_launchers_onde_ela_estiver(self):
        editor = self.open(launcher_tabs=[*CATEGORIES, LAUNCHERS])
        choice = editor.build_category_choice(editor._app_details(0))
        self.assertEqual((choice.items, choice.get_active()), (["Jogos", "Vídeos", "Launchers"], 2))

    def test_ocultar_e_mostrar_vale_para_todas(self):
        editor = self.two()
        for name in ("Todos", "Jogos", "Vídeos", "Vídeos"):
            self.row(editor, name).eye.clicked()
        shown = lambda shown_in: [(row.shown, row.get_style_context().has_class("dimmed"), row.eye.label)          # noqa: E731
                                  for row in self.rows(shown_in)]
        off, on = (False, True, "Mostrar"), (True, False, "Ocultar")
        self.assertEqual(shown(editor), [off, on, off, on])
        self.assertEqual(self.saved(editor), ([("Jogos", "alarm"), ("Vídeos", "")], ["v", "g"]), "nada mais muda")
        self.assertEqual(STORE.load()["hidden_categories"], ["*", "g"])
        again = cg.Editor()
        self.addCleanup(again.win.destroy)
        self.assertEqual(shown(again), [off, on, off, on])
        self.assertEqual([row.eye.frame for row in again.category_table.rows], [4, 0, 4, 0], "sem animar na abertura")

    def test_o_olho_passa_pelos_quadros_do_meio_e_inverte_no_caminho(self):
        editor = self.two()
        eye, frames = self.row(editor, "Jogos").eye, []
        with mock.patch.object(eye, "show_icon", frames.append):
            eye.clicked()
            self.assertTrue(gui_support.pump_until(lambda: eye.source is None, 1500))
            self.assertEqual(frames, ["eye-1", "eye-2", "eye-3", "eye-4"])
            frames.clear()
            eye.clicked()
            self.assertTrue(gui_support.pump_until(lambda: len(frames) >= 2, 1500))
            eye.clicked()
            self.assertTrue(gui_support.pump_until(lambda: eye.source is None, 1500))
        self.assertEqual((frames[0], frames[-1], eye.frame), ("eye-3", "eye-4", 4))
        steps = [int(name[-1]) for name in frames]
        self.assertTrue(all(abs(a - b) == 1 for a, b in zip(steps, steps[1:])), steps)

    def test_todos_so_tem_o_olho(self):
        editor = self.two()
        editor.category_dialog = lambda *_args: self.fail("abriu a edição")
        row = self.row(editor, "Todos")
        self.assertEqual(row.buttons, [row.eye])
        row.eye.grab_focus()
        for shortcut in ("edit", "remove"):
            editor.status.set_text("")
            self.assertTrue(editor.run_table_shortcut(shortcut))
            self.assertIn("só pode ser ocultada", editor.status.get_text())
        self.assertTrue(row.shown)
        self.assertEqual(self.saved(editor), ([("Jogos", "alarm"), ("Vídeos", "")], ["v", "g"]))

    def test_atalhos_e_legenda_valem_de_qualquer_botao_da_linha(self):
        editor = self.two()
        edited = []
        editor.category_dialog = lambda name, icon: edited.append(name) or {"name": name + "!", "icon": icon}
        row = self.row(editor, "Jogos")
        for button, action in ((row.eye, "Ocultar"), (row.down, "Descer")):
            button.grab_focus()
            for keyboard, text in ((False, f"A: {action} · X: Remover · Y: Editar"), (True, f"ENTER: {action} · DEL: Remover")):
                editor.keyboard_mouse_active = keyboard
                editor.update_table_hint()
                self.assertEqual(editor.category_table.hint.get_text().upper(), text.upper())
            self.assertTrue(editor.run_table_shortcut("edit"))
        self.assertEqual((edited, row.name), (["Jogos", "Jogos!"], "Jogos!!"))
        for button, text in ((row.edit, "A: Editar · X: Remover"), (row.remove, "A: Remover · Y: Editar")):
            button.grab_focus()
            editor.keyboard_mouse_active = False
            editor.update_table_hint()
            self.assertEqual(editor.category_table.hint.get_text(), text, "sem repetir")
        self.answer(Gtk.ResponseType.OK)
        self.assertTrue(editor.run_table_shortcut("remove"))
        self.assertEqual([each.name for each in editor.category_table.created], ["Launchers", "Vídeos"])
        editor.category_table.add_button.grab_focus()
        self.assertFalse(editor.run_table_shortcut("remove"), "o de adicionar não é de linha nenhuma")

    def test_ate_cinco_linhas_a_vista_e_o_de_adicionar_sempre(self):
        many = [{"id": str(n), "name": f"C{n}", "icon": ""} for n in range(8)]
        for created, seen in ((1, 2), (4, 5), (8, 5)):
            editor = self.open(launcher_tabs=many[:created])
            table = editor.category_table
            gui_support.pump(100)
            self.assertEqual(table.scroller.get_allocated_height(), seen * table.ROW_HEIGHT)
            table.rows[-1].eye.grab_focus()
            gui_support.pump(200)
            bar = table.scroller.get_vadjustment()
            bottom = table.rows[-1].get_allocation().y + table.ROW_HEIGHT
            self.assertLessEqual(bottom, bar.get_value() + bar.get_page_size(), "a linha em foco aparece inteira")
            self.assertTrue(table.add_button.get_mapped())
            self.assertFalse(table.add_button.is_ancestor(table.scroller), "não rola com as linhas")
            self.assertGreater(table.rows[0].get_allocated_width(), 400)

    def test_dialogo_da_categoria(self):
        editor = self.open()
        dialog = editor.build_category_dialog("Jogos", "alarm")
        self.addCleanup(dialog.destroy)
        marked = lambda: [icon for icon, button in dialog.icon_buttons.items()                       # noqa: E731
                          if button.get_style_context().has_class("current")]
        self.assertEqual(marked(), ["alarm"])
        dialog.icon_buttons[""].clicked()
        self.assertEqual((dialog.icon, marked()), ("", [""]))

        def fill(shown):
            shown.name_field.set_text("  Filmes ")
            shown.icon_buttons["alarm"].clicked()
            return Gtk.ResponseType.OK
        with mock.patch.object(categories_section.Dialog, "run", fill):
            self.assertEqual(editor.category_dialog("", ""), {"name": "Filmes", "icon": "alarm"})


if __name__ == "__main__":
    unittest.main()
