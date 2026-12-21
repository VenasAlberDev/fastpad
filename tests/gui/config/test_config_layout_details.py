"""0.10.18: navegação ↑ sem 'dar a volta', margens padronizadas, Opção Inicial larga, grade em 3 colunas."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.common.button_labels import BUTTON_FUNCTIONS  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from gi.repository import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: [
    {"id": "serial:A", "name": "Pad A", "detail": "A"}, {"id": "serial:B", "name": "Pad B", "detail": "B"}]
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "Heroic",
    "applications": [{"name": "Heroic", "command": "/bin/true", "arguments": ""},
                     {"name": "Steam (Big Picture)", "command": "/bin/true", "arguments": ""},
                     {"name": "Um nome de aplicativo bem comprido para testar", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def box(widget, reference):
    x, y = widget.translate_coordinates(reference, 0, 0)
    return x, y, widget.get_allocated_width(), widget.get_allocated_height()


class LayoutFixes(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.wait_shown(self.e.win)
        self.adj = self.e.settings_scroll.get_vadjustment()

    def tearDown(self):
        self.e.win.destroy()

    # --- 1. navegação para cima
    def test_seta_para_cima_na_primeira_linha_nao_da_a_volta_para_o_fim(self):
        e = self.e
        e._focus(e.view, select_tree=True, row_index=0)
        gui_support.pump(500)
        for _ in range(3):
            e.navigate_focus("up")
            gui_support.pump(500)
        self.assertIs(e.win.get_focus(), e.help_button, "a Ajuda é o primeiro item: subir mais não sai dela")
        self.assertAlmostEqual(self.adj.get_value(), 0.0, delta=1.5, msg="o scroll deixou o topo")

    def test_subir_por_toda_a_pagina_termina_no_topo(self):
        e = self.e
        e._focus(e.launcher_hotkey_button)
        gui_support.pump(500)
        for _ in range(60):
            e.navigate_focus("up")
            gui_support.pump(30)
            if e.win.get_focus() is e.view and e.selected_index() == 0:
                break
        gui_support.pump(600)
        self.assertIs(e.win.get_focus(), e.view)
        self.assertEqual(e.selected_index(), 0)
        for _ in range(3):
            e.navigate_focus("up")
        gui_support.pump(600)
        self.assertIs(e.win.get_focus(), e.help_button)
        self.assertAlmostEqual(self.adj.get_value(), 0.0, delta=1.5)

    # --- 3. Opção Inicial larga e estável
    def test_opcao_inicial_tem_largura_fixa_e_generosa(self):
        e = self.e
        widths = set()
        for index in range(3):
            e.default_combo.set_active(index)
            gui_support.pump(150)
            widths.add(e.default_combo.get_allocated_width())
        self.assertEqual(len(widths), 1, f"a largura muda com o aplicativo: {widths}")
        self.assertGreaterEqual(widths.pop(), 260)

    def test_opcao_inicial_continua_alinhada_a_direita_da_tabela(self):
        e = self.e
        tx, _y, tw, _h = box(e.view.get_parent(), e.win)
        cx, _cy, cw, _ch = box(e.default_combo, e.win)
        self.assertEqual(cx + cw, tx + tw)

    # --- 4/5. grade
    def test_grade_sem_super_e_sem_iniciar_app(self):
        e = self.e
        self.assertEqual(set(e.button_action_key_labels),
                         {"dpad_up", "dpad_left", "dpad_down", "dpad_right", "confirm", "back", "close", "edit",
                          "select", "launcher_shortcut"})
        texts = " ".join(b.get_label() for b in e.button_action_key_labels.values())
        self.assertNotIn("SUPER", texts)
        e.keyboard_mouse_active = False
        gui_support.pump(150)
        shown = [w for w in e.button_action_grid.get_children()]
        labels = " ".join(c.get_children()[1].get_label() for c in shown)
        self.assertNotIn("Iniciar app", labels)
        self.assertNotIn("Parte do atalho", labels)

    def test_setas_em_formato_de_teclado(self):
        e = self.e
        cell = lambda key: box(e.button_action_key_labels[key], e.win)  # noqa: E731
        up, left, down, right = (cell(k) for k in ("dpad_up", "dpad_left", "dpad_down", "dpad_right"))
        self.assertEqual(up[0], down[0], "↑ deve ficar na mesma coluna de ↓")
        self.assertLess(up[1], down[1])
        self.assertEqual(left[1], down[1])
        self.assertEqual(right[1], down[1])
        self.assertLess(left[0], down[0])
        self.assertLess(down[0], right[0])

    def test_tres_colunas_fixas(self):
        e = self.e
        cells = e.button_action_cells
        self.assertEqual({c for _r, c in cells.values()}, {0, 1, 2})
        self.assertEqual(e.button_action_columns, 3)
        e.win.resize(1400, 800)
        gui_support.wait_shown(e.win)
        self.assertEqual(e.button_action_columns, 3, "a grade não pode mudar de colunas com a janela")

    # --- margens
    def test_tabela_de_controles_tem_folga_inferior_apos_a_ultima_linha(self):
        e = self.e
        last = Gtk.TreePath.new_from_indices([len(e.device_store) - 1])
        area = e.device_view.get_cell_area(last, e.device_view.get_column(1))
        scroller = e.device_view.get_parent()
        bottom_gap = scroller.get_allocated_height() - (area.y + area.height)
        self.assertGreaterEqual(bottom_gap, 8, f"a última linha encosta no fim da tabela ({bottom_gap}px)")

    def test_tabela_de_aplicativos_manteve_a_folga_inferior_original(self):
        e = self.e
        scroller = e.view.get_parent()
        self.assertGreaterEqual(scroller.get_min_content_height(), 210)

    def test_rodape_com_status_na_mesma_linha_dos_botoes(self):
        e = self.e
        self.assertIs(e.status.get_parent(), e.close_button.get_parent())
        self.assertIs(e.save_button.get_parent(), e.close_button.get_parent())

    def test_distancia_entre_a_area_rolavel_e_o_rodape_segue_a_escala(self):
        e = self.e
        _x, y, _w, h = box(e.settings_scroll, e.win)
        _x2, y2, _w2, _h2 = box(e.save_button, e.win)
        self.assertEqual(y2 - (y + h), cg.UI_GAP_L)

    def test_descricao_ao_lado_do_botao_usa_o_espacamento_padrao(self):
        e = self.e
        for item in e.button_action_widgets.values():
            self.assertEqual(item.get_spacing(), cg.UI_GAP_S)

    def test_rotulos_de_remapeamento_sem_letras_do_controle(self):
        for key, label in BUTTON_FUNCTIONS:
            self.assertNotIn(" / ", label, label)
