"""Validação da 1.0.0-beta.3: geometria e foco de "Configurar iniciador", confirmação única e
"Restaurar padrões" só da página visível."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from input import keyboard as km  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
Gtk = cg.Gtk
State = Gtk.StateFlags


def descendants(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from descendants(child)


class Base(unittest.TestCase):
    def setUp(self):
        write_config({**sample_config(), "launcher_tabs": [{"id": "g", "name": "Jogos"}], "autolaunch_devices": [{"id": "serial:A", "name": "Pad A"}]})
        self.editor = cg.Editor()
        self.addCleanup(self.editor.win.destroy)


class ConfigurarIniciador(Base):
    def setUp(self):
        super().setUp()
        self.dialog = self.editor.build_app_dialog(("App", "/bin/true", ""), {})
        self.addCleanup(self.dialog.destroy)
        self.parts = self.dialog.app_dialog_parts
        self.dialog.show_all()
        gui_support.pump(300)

    def test_nada_muda_de_lugar_nem_de_tamanho_em_nenhum_estado(self):
        mapped = [widget for widget in descendants(self.dialog) if widget.get_mapped()]

        def geometry():
            self.dialog.check_resize()
            gui_support.pump(30)
            return [(box.x, box.y, box.width, box.height) for box in (w.get_allocation() for w in mapped)]

        every = State.BACKDROP | State.FOCUSED | State.PRELIGHT | State.ACTIVE
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-enable-animations", False)
        self.dialog.set_focus(None)
        for widget in mapped:
            widget.unset_state_flags(every)
        rest = geometry()

        def check(widgets, flags, label):
            for widget in widgets:
                widget.set_state_flags(flags, False)
            moved = [(type(w).__name__, a, b) for w, a, b in zip(mapped, rest, geometry()) if a != b]
            for widget in widgets:
                widget.unset_state_flags(flags)
            self.assertEqual(moved, [], label)

        check(mapped, State.BACKDROP, "janela sem foco")
        for widget in self.parts["widgets"]:
            for flags in (State.FOCUSED, State.PRELIGHT, State.ACTIVE, State.FOCUSED | State.BACKDROP):
                check([widget], flags, (type(widget).__name__, flags.value_nicks))

    def test_opcao_com_o_foco_fica_destacada_como_nas_configuracoes(self):
        option = self.parts["autostart"]
        context = option.get_style_context()
        self.assertTrue(context.has_class("behavior-option"))

        def border():
            return context.get_property("border-top-color", option.get_state_flags()).to_string()
        self.parts["fields"][0].grab_focus()
        gui_support.pump(50)
        rest = border()
        option.grab_focus()
        self.assertTrue(gui_support.pump_until(lambda: border() == "rgb(147,197,253)"), border())    # app_focus_border
        self.parts["fields"][0].grab_focus()
        self.assertTrue(gui_support.pump_until(lambda: border() == rest))
        self.assertNotEqual(rest, "rgb(147,197,253)")

    def test_nao_ha_confirmacao_por_aplicativo(self):
        labels = [w.get_label() for w in descendants(self.dialog) if isinstance(w, Gtk.CheckButton)]
        self.assertEqual(labels, ["Iniciar quando qualquer controle for conectado"])


class RestaurarPadroes(Base):
    def change_everything(self, page):
        dialog = self.editor.build_remap_dialog(page)
        self.addCleanup(dialog.destroy)
        self.editor.keyboard_draft["edit"] = "e"
        self.editor.hotkey_draft = {"code": 88, "name": "F12", "combo": []}
        self.editor.remap_draft["confirm"] = 305
        self.editor.pad_combo_draft = [310, 311]
        self.editor._reset_remap_defaults()

    def test_pagina_do_teclado_nao_mexe_no_controle(self):
        self.change_everything("keyboard")
        self.assertEqual(self.editor.keyboard_draft, km.DEFAULT_KEYBOARD_MAPPING)
        self.assertEqual(self.editor.hotkey_draft, {"code": 148, "name": "", "combo": []})
        self.assertEqual((self.editor.remap_draft["confirm"], self.editor.pad_combo_draft), (305, [310, 311]))

    def test_pagina_do_controle_nao_mexe_no_teclado(self):
        self.change_everything("gamepad")
        self.assertEqual(self.editor.remap_draft, DEFAULT_BUTTON_MAPPING)
        self.assertEqual(self.editor.pad_combo_draft, [])
        self.assertEqual(self.editor.keyboard_draft["edit"], "e")
        self.assertEqual(self.editor.hotkey_draft["code"], 88)


def row_background(tree):
    """Cor com que a tabela pinta a linha selecionada sem o foco do teclado."""
    context = tree.get_style_context()
    context.save()
    context.set_state(State.SELECTED)
    color = context.get_background_color(State.SELECTED).to_string()
    context.restore()
    return color


class SelecaoQueFicavaParaTras(Base):
    """Só o item em foco aparece marcado. A linha cinza fica apenas nos botões que agem sobre ela."""
    KEPT, HIDDEN = "rgb(57,70,85)", "rgb(29,39,51)"

    def setUp(self):
        super().setUp()
        self.editor.win.show_all()
        gui_support.pump(200)

    def go(self, direction):
        self.editor.navigate_focus(direction)
        gui_support.pump(60)

    def test_campo_de_texto_nao_fica_com_o_texto_selecionado(self):
        dialog = self.editor.build_app_dialog(("App", "/bin/true", "--fullscreen"), {})
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        fields = dialog.app_dialog_parts["fields"]
        fields[2].grab_focus()
        gui_support.pump(60)
        self.assertTrue(fields[2].get_selection_bounds(), "em foco, o texto vem selecionado")
        dialog.app_dialog_parts["device_view"].grab_focus()
        gui_support.pump(60)
        self.assertFalse(fields[2].get_selection_bounds())
        self.assertEqual(fields[2].get_text(), "--fullscreen")

    def test_tabela_de_aplicativos(self):
        editor = self.editor
        editor._focus(editor.view, select_tree=True, row_index=len(editor.store) - 1)
        gui_support.pump(60)
        self.go("down")
        self.assertIs(editor.win.get_focus(), editor.action_buttons[0])
        self.assertEqual(row_background(editor.view), self.KEPT, "Editar e Remover agem sobre esta linha")
        self.go("down")
        self.assertIs(editor.win.get_focus(), editor.category_table.rows[0].eye)
        self.assertEqual(row_background(editor.view), self.HIDDEN)
        self.go("up")
        self.assertEqual(row_background(editor.view), self.KEPT)
        self.assertEqual(editor.selected_index(), len(editor.store) - 1, "a volta a Editar mantém o alvo")

    def test_cada_secao_acende_com_os_seus_itens_e_so_ela(self):
        """Até a beta.9 só "Comportamento" acendia, e só com as caixas de marcar."""
        editor = self.editor
        items = {
            editor.apps_section: (editor.view, editor.help_button, editor.default_combo),
            editor.behavior_section: (editor.any, editor.open_logs_button),
            editor.device_section: (editor.device_view, editor.remove_device_button),
            editor.button_actions_section: (editor.remap_button, editor.launcher_hotkey_button),
        }
        for section, widgets in items.items():
            for widget in widgets:
                widget.grab_focus()
                lit = [other for other in items if other.get_style_context().has_class("focused")]
                self.assertEqual(lit, [section])
        editor.close_button.grab_focus()
        self.assertFalse([other for other in items if other.get_style_context().has_class("focused")])

    def test_a_linha_continua_em_uso_ao_ir_da_tabela_direto_a_opcao_inicial(self):
        """Com o mouse dá para ir da tabela à Opção Inicial sem passar por Editar (beta.10)."""
        editor = self.editor
        editor._focus(editor.view, select_tree=True, row_index=0)
        gui_support.pump(50)
        editor.default_combo.grab_focus()
        gui_support.pump(50)
        self.assertEqual(editor.selected_index(), 0)
        self.assertTrue(editor.view.get_style_context().has_class("row-in-use"))

    def test_tabela_de_controles(self):
        editor = self.editor
        editor._focus(editor.device_view, select_tree=True, row_index=0)
        gui_support.pump(60)
        self.go("down")
        self.assertIs(editor.win.get_focus(), editor.remove_device_button)
        self.assertEqual(row_background(editor.device_view), self.KEPT)
        self.go("down")
        self.assertIs(editor.win.get_focus(), editor.mouse_buttons_button)
        self.assertEqual(row_background(editor.device_view), self.HIDDEN)

    def test_tabela_do_iniciador(self):
        self.editor.action_buttons[1].grab_focus()      # a tela é aberta pelo botão Editar
        dialog = self.editor.build_app_dialog(("App", "/bin/true", ""), {})
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        table = dialog.app_dialog_parts["device_view"]
        table.grab_focus()
        table.set_cursor(Gtk.TreePath.new_from_indices([0]))
        gui_support.pump(60)
        self.assertEqual(row_background(table), self.KEPT, "janela inativa com a tabela em foco")
        dialog.app_dialog_parts["autostart"].grab_focus()
        gui_support.pump(60)
        self.assertEqual(row_background(table), self.HIDDEN)
