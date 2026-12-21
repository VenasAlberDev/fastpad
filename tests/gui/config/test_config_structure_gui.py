"""Onde fica cada parte da janela de configurações, conferido na árvore de widgets do GTK.

Beta.11: substitui asserções antigas que procuravam essas linhas no código-fonte. O que é medido em pixels fica
em test_config_window_layout.py.
"""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config, write_config  # noqa: E402
from ui.common import dialogs  # noqa: E402
from ui.components.section import Section  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.gtk import Gdk, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []


def child_props(widget):
    parent = widget.get_parent()
    return {name: parent.child_get_property(widget, name) for name in ("pack-type", "expand")} \
        if isinstance(parent, Gtk.Box) else {}


class ConfigStructure(unittest.TestCase):
    def setUp(self):
        write_config(sample_config())
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        gui_support.wait_shown(self.e.win)

    # --- escala de espaçamento e seções
    def test_escala_de_espacamento(self):
        self.assertEqual((dialogs.UI_GAP_L, dialogs.UI_SECTION_PADDING), (24, 16))
        self.assertEqual(Section("x").get_spacing(), dialogs.UI_GAP_M)

    def test_aplicativos_e_uma_secao_com_a_ajuda_no_canto_e_rola_com_o_conteudo(self):
        e = self.e
        self.assertIsInstance(e.apps_section, Section)
        self.assertEqual(e.apps_section.title.get_label(), "Aplicativos")
        self.assertIs(e.help_button.get_ancestor(Section), e.apps_section)
        self.assertEqual(child_props(e.help_button)["pack-type"], Gtk.PackType.END)
        self.assertTrue(child_props(e.apps_section.title)["expand"])
        self.assertIs(e.view.scroller.get_ancestor(Section), e.apps_section)
        # título e Ajuda rolam com a página, não ficam presos fora dela
        self.assertIs(e.help_button.get_ancestor(Gtk.ScrolledWindow), e.settings_scroll)
        self.assertIs(e.apps_section.title.get_ancestor(Gtk.ScrolledWindow), e.settings_scroll)

    def test_opcao_inicial_divide_a_linha_com_adicionar_editar_remover_e_fica_a_direita(self):
        e = self.e
        row = e.default_combo.get_parent()
        buttons = [child for child in row.get_children() if isinstance(child, Gtk.Button)]
        self.assertGreaterEqual(len(buttons), 3)
        self.assertEqual(child_props(e.default_combo)["pack-type"], Gtk.PackType.END)
        self.assertIs(row.get_parent(), e.apps_section)

    # --- grade "Botões e ações"
    def test_botoes_e_acoes_e_uma_secao_com_remapear_no_canto_direito(self):
        e = self.e
        self.assertEqual(e.button_actions_section.title.get_label(), "Botões e ações")
        self.assertIs(e.remap_button.get_ancestor(Section), e.button_actions_section)
        self.assertEqual(child_props(e.remap_button)["pack-type"], Gtk.PackType.END)
        self.assertTrue(child_props(e.button_actions_section.title)["expand"])

    def test_atalho_global_e_uma_celula_da_ultima_linha_da_grade(self):
        e = self.e
        grid = e.button_action_grid
        item = e.button_action_widgets["launcher_shortcut"]
        self.assertEqual([grid.child_get_property(item, name) for name in ("top-attach", "left-attach", "width")],
                         [3, 0, 3])
        self.assertEqual(max(grid.child_get_property(child, "top-attach") for child in grid.get_children()), 3)
        texts = [child.get_label() for child in item.get_children() if isinstance(child, Gtk.Label)]
        self.assertEqual(texts, ["Atalho Global"])
        self.assertIs(e.button_action_key_labels["launcher_shortcut"], e.launcher_hotkey_button)
        self.assertFalse(hasattr(e, "shortcut_action_hint"))         # nada de dica solta fora da grade

    def test_teclas_da_grade_tem_tamanho_fixo(self):
        for key, button in self.e.button_action_key_labels.items():
            expected = (190, 38) if key == "launcher_shortcut" else (112, 38)
            self.assertEqual(tuple(button.get_size_request()), expected, key)

    def test_rodape_abre_o_launcher(self):
        self.assertEqual(self.e.save_button.get_label(), "Abrir Launcher")
        called = []
        original = cg.Editor.open_launcher
        cg.Editor.open_launcher = lambda _self, *_args: called.append(True)   # o botão liga a função ao ser criado
        try:
            other = cg.Editor()
            self.addCleanup(other.win.destroy)
            other.save_button.clicked()
        finally:
            cg.Editor.open_launcher = original
        self.assertEqual(called, [True])

    def test_as_duas_tabelas_tem_linhas_da_mesma_altura(self):
        for view in (self.e.view, self.e.device_view):
            pads = {renderer.get_property("ypad") for column in view.get_columns() for renderer in column.get_cells()
                    if isinstance(renderer, Gtk.CellRendererText)}
            self.assertEqual(pads, {12})

    def test_botoes_e_acoes_e_a_ultima_secao_sem_espacador_depois(self):
        root = self.e.button_actions_section.get_parent()
        self.assertIs(root.get_children()[-1], self.e.button_actions_section)

    # --- rolagem
    def test_roda_do_mouse_cancela_a_animacao_de_foco_pendente(self):
        e = self.e
        adjustment = e.settings_scroll.get_vadjustment()
        adjustment.set_value(0)
        e.animate_scroll_to(adjustment.get_upper())
        self.assertIsNotNone(e.scroll_animation_source)
        event = Gdk.Event.new(Gdk.EventType.SCROLL)
        event.window = e.settings_scroll.get_window()
        event.direction = Gdk.ScrollDirection.SMOOTH
        event.delta_x, event.delta_y = 0.0, 1.0
        event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        e.on_settings_scroll(e.settings_scroll, event)
        self.assertIsNone(e.scroll_animation_source)
        self.assertIsNone(e.scroll_animation_state)
        after_wheel = adjustment.get_value()
        gui_support.pump(300)                     # a animação antiga não pode continuar depois
        self.assertEqual(adjustment.get_value(), after_wheel)

    # --- barra de título
    def test_controles_da_janela_tem_a_largura_natural(self):
        box = self.e.header_control_box
        self.assertFalse(box.get_homogeneous())
        self.assertEqual(box.get_spacing(), 6)
        self.assertEqual(tuple(box.get_size_request()), (-1, -1))

    def test_minimizar_maximizar_e_fechar_funcionam(self):
        """Beta.13: substitui a busca de "(36, 36)" e das funções no código. Sem gerenciador de janelas no Xvfb, o
        pedido ao sistema é registrado em vez de conferido no estado da janela."""
        e = self.e
        minimize, maximize, close = e.header_control_buttons
        for button in (minimize, maximize, close):
            allocation = button.get_allocation()
            self.assertGreaterEqual((allocation.width, allocation.height), (36, 36))
            self.assertIs(button.get_ancestor(Gtk.HeaderBar), e.win.get_titlebar())
        calls = []
        e.win.iconify = lambda: calls.append("iconify")
        e.win.maximize = lambda: calls.append("maximize")
        e.win.unmaximize = lambda: calls.append("unmaximize")
        maximized = [False]
        e.win.is_maximized = lambda: maximized[0]
        minimize.clicked()
        maximize.clicked()
        maximized[0] = True
        maximize.clicked()
        self.assertEqual(calls, ["iconify", "maximize", "unmaximize"])
        closed = []
        e.win.connect("destroy", lambda *_: closed.append(True))
        close.clicked()
        gui_support.pump(50)
        self.assertEqual(closed, [True], "fechar sai do configurador")

    # --- remover iniciador
    def test_remover_tira_a_linha_escolhida_e_avisa_que_falta_salvar(self):
        e = self.e
        e.view.set_cursor(Gtk.TreePath.new_from_indices([0]))
        e.remove_app()
        self.assertEqual([row[0] for row in e.store], ["Steam (Big Picture)"])
        self.assertEqual(e.status.get_text(),
                         "Iniciador removido. Use Abrir Launcher ou Sair para salvar.")
        self.assertEqual(e.data["default_application"], "Steam (Big Picture)", "a opção inicial passa para o próximo")

    def test_remover_sem_linha_escolhida_pede_para_escolher(self):
        e = self.e
        e.view.get_selection().unselect_all()
        e.remove_app()
        self.assertEqual(len(e.store), 2)
        self.assertEqual(e.status.get_text(), "Selecione um iniciador na lista para remover.")
