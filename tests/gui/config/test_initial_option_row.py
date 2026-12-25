"""0.10.16 item 2: "Opção Inicial" fica na mesma linha de Adicionar/Editar/Remover."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from config_support import sample_config  # noqa: E402

cg.find_gamepad = lambda path=None: None


def rect_in(widget, ancestor):
    result = widget.translate_coordinates(ancestor, 0, 0)
    assert result is not None, "widget fora da janela / não alocado"
    x, y = result
    return x, y, widget.get_allocated_width(), widget.get_allocated_height()


class InitialOptionRow(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, {**sample_config(), "launcher_tabs": [{"id": "g", "name": "Jogos"}]})
        self.editor = cg.Editor()
        gui_support.pump(500)

    def tearDown(self):
        self.editor.win.destroy()

    def row_widgets(self):
        e = self.editor
        label = None
        node = e.default_combo.get_parent()
        for child in node.get_children():
            if hasattr(child, "get_text") and child.get_text() == "Opção Inicial":
                label = child
        return [*e.action_buttons, label, e.default_combo]

    def test_mesma_linha_horizontal(self):
        e = self.editor
        widgets = self.row_widgets()
        self.assertTrue(all(w is not None for w in widgets), "rótulo 'Opção Inicial' não está no mesmo contêiner do seletor")
        centers = []
        for w in widgets:
            x, y, width, height = rect_in(w, e.win)
            centers.append(y + height / 2)
        self.assertLess(max(centers) - min(centers), 6, f"centros verticais divergentes: {centers}")

    def test_sem_sobreposicao_nem_corte(self):
        e = self.editor
        win_w = e.win.get_allocated_width()
        rects = sorted(rect_in(w, e.win) for w in self.row_widgets())
        for (x1, _y1, w1, _h1), (x2, _y2, _w2, _h2) in zip(rects, rects[1:]):
            self.assertLessEqual(x1 + w1, x2, "widgets da linha se sobrepõem")
        x, _y, width, _h = rects[-1]
        self.assertLessEqual(x + width, win_w)

    def test_combo_a_direita_dos_botoes(self):
        e = self.editor
        combo_x = rect_in(e.default_combo, e.win)[0]
        last_button_right = max(rect_in(b, e.win)[0] + rect_in(b, e.win)[2] for b in e.action_buttons)
        self.assertGreater(combo_x, last_button_right)

    def test_navegacao_horizontal_percorre_a_linha_toda(self):
        e = self.editor
        e._focus(e.action_buttons[-1])
        gui_support.pump(50)
        e.navigate_focus("right")
        gui_support.pump(50)
        self.assertIs(gui_support.focused_in(e.win, [e.default_combo]), e.default_combo)
        e.navigate_focus("left")
        gui_support.pump(50)
        self.assertIs(gui_support.focused_in(e.win, e.action_buttons), e.action_buttons[-1])

    def test_navegacao_vertical(self):
        e = self.editor
        e._focus(e.default_combo)
        gui_support.pump(50)
        e.navigate_focus("down")
        gui_support.pump(50)
        self.assertIs(e.win.get_focus(), e.category_table.rows[0].eye, "a tabela das categorias")
        e.navigate_focus("up")
        gui_support.pump(50)
        row = [*e.action_buttons, e.default_combo]
        self.assertIsNotNone(gui_support.focused_in(e.win, row), "voltar das categorias deve cair na linha de opções")
        e._focus(e.action_buttons[1])
        gui_support.pump(50)
        e.navigate_focus("up")
        gui_support.pump(50)
        self.assertIs(gui_support.focused_in(e.win, [e.view]), e.view)

    def test_selecao_e_persistencia_da_opcao_inicial(self):
        e = self.editor
        e.default_combo.set_active(1)
        data = e.collect_config()
        self.assertEqual(data["default_application"], e.store[1][0])
        e.default_combo.set_active(0)
        self.assertEqual(e.collect_config()["default_application"], e.store[0][0])
