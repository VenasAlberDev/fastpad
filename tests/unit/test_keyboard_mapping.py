"""0.10.18: mapeamento de teclado (puro) e navegação em grade com células vazias."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from input import keyboard as km  # noqa: E402
from input import spatial  # noqa: E402

CELLS = {  # grade em formato de teclado: setas em T invertido, depois 3 colunas
    "up": (0, 1), "left": (1, 0), "down": (1, 1), "right": (1, 2),
    "confirm": (2, 0), "back": (2, 1), "close": (2, 2),
    "edit": (3, 0), "select": (3, 1), "shortcut": (3, 2),
}


def grid_neighbor(cells, current, direction):
    """O vizinho na tela, com cada célula (linha, coluna) no seu lugar."""
    rects = {key: spatial.Rect(column * 200, row * 60, 180, 50) for key, (row, column) in cells.items()}
    return spatial.neighbor(rects, current, direction)


class Mapping(unittest.TestCase):
    def test_padrao_cobre_todas_as_acoes(self):
        self.assertEqual(set(km.DEFAULT_KEYBOARD_MAPPING), set(km.KEYBOARD_ACTION_NAMES))
        self.assertEqual(km.normalize_keyboard_mapping(None), km.DEFAULT_KEYBOARD_MAPPING)

    def test_padrao_bate_com_o_que_o_launcher_ja_fazia(self):
        d = km.DEFAULT_KEYBOARD_MAPPING
        self.assertEqual((d["confirm"], d["back"], d["edit"], d["close"]), ("Return", "Escape", "y", "x"))
        self.assertEqual((d["up"], d["down"], d["left"], d["right"]), ("Up", "Down", "Left", "Right"))

    def test_normaliza_lixo_e_preserva_valores_validos(self):
        raw = {"confirm": "  space ", "back": 5, "edit": "", "close": "X", "foo": "bar", "settings": None}
        result = km.normalize_keyboard_mapping(raw)
        self.assertEqual(result["confirm"], "space")
        self.assertEqual(result["back"], "Escape")           # inválido -> padrão
        self.assertEqual(result["edit"], "y")
        self.assertEqual(result["close"], "x")               # letras são minúsculas
        self.assertNotIn("foo", result)

    def test_duplicatas_voltam_ao_padrao_da_acao_posterior(self):
        result = km.normalize_keyboard_mapping({"confirm": "z", "edit": "z"})
        self.assertEqual(result["confirm"], "z")
        self.assertEqual(result["edit"], "y")
        self.assertEqual(len(set(result.values())), len(result))

    def test_rotulos(self):
        self.assertEqual([km.key_label(n) for n in ("Up", "Down", "Left", "Right")], ["↑", "↓", "←", "→"])
        self.assertEqual(km.key_label("Return"), "ENTER")
        self.assertEqual(km.key_label("Escape"), "ESC")
        self.assertEqual(km.key_label("space"), "ESPAÇO")
        self.assertEqual(km.key_label("y"), "Y")
        self.assertEqual(km.key_label("F5"), "F5")
        self.assertEqual(km.key_label(""), "—")

    def test_validacao_de_atribuicao(self):
        m = dict(km.DEFAULT_KEYBOARD_MAPPING)
        self.assertIsNone(km.validate_assignment(m, "edit", "e"))
        self.assertIn("Confirmar", km.validate_assignment(m, "edit", "Return"))
        self.assertIsNone(km.validate_assignment(m, "edit", "y"))          # a própria tecla é válida
        for modifier in ("Shift_L", "Control_L", "Alt_L", "Super_L", "ISO_Level3_Shift"):
            self.assertIsNotNone(km.validate_assignment(m, "edit", modifier), modifier)

    def test_aplicar_atribuicao(self):
        m = km.assign(dict(km.DEFAULT_KEYBOARD_MAPPING), "edit", "E")
        self.assertEqual(m["edit"], "e")
        self.assertEqual(km.DEFAULT_KEYBOARD_MAPPING["edit"], "y", "o padrão não pode ser mutado")

    def test_acao_da_tecla(self):
        m = km.DEFAULT_KEYBOARD_MAPPING
        self.assertEqual(km.action_for_key(m, "Return"), "confirm")
        self.assertEqual(km.action_for_key(m, "Y"), "edit")
        self.assertIsNone(km.action_for_key(m, "q"))


class PositionedGrid(unittest.TestCase):
    def test_setas_em_t_invertido(self):
        nav = lambda cur, d: grid_neighbor(CELLS, cur, d)  # noqa: E731
        self.assertEqual(nav("up", "down"), "down")
        self.assertEqual(nav("down", "up"), "up")
        self.assertEqual(nav("left", "right"), "down")
        self.assertEqual(nav("down", "right"), "right")
        self.assertEqual(nav("right", "left"), "down")
        self.assertIsNone(nav("left", "left"))
        self.assertIsNone(nav("right", "right"))

    def test_para_cima_a_partir_dos_cantos_vai_para_a_unica_tecla_acima(self):
        self.assertEqual(grid_neighbor(CELLS, "left", "up"), "up")
        self.assertEqual(grid_neighbor(CELLS, "right", "up"), "up")

    def test_descer_a_partir_das_setas_mantem_a_coluna(self):
        self.assertEqual(grid_neighbor(CELLS, "left", "down"), "confirm")
        self.assertEqual(grid_neighbor(CELLS, "down", "down"), "back")
        self.assertEqual(grid_neighbor(CELLS, "right", "down"), "close")
        self.assertEqual(grid_neighbor(CELLS, "up", "down"), "down")

    def test_ultima_linha_nao_tem_abaixo_e_primeira_nao_tem_acima(self):
        for key in ("edit", "select", "shortcut"):
            self.assertIsNone(grid_neighbor(CELLS, key, "down"))
        self.assertIsNone(grid_neighbor(CELLS, "up", "up"))

    def test_horizontal_na_ultima_linhas(self):
        self.assertEqual(grid_neighbor(CELLS, "edit", "right"), "select")
        self.assertEqual(grid_neighbor(CELLS, "shortcut", "left"), "select")
        self.assertIsNone(grid_neighbor(CELLS, "edit", "left"))

    def test_nunca_sai_da_grade_nem_fica_preso_em_ciclo(self):
        for start in CELLS:
            key = start
            for _ in range(20):
                key = grid_neighbor(CELLS, key, "down") or key
            self.assertIn(CELLS[key][0], (2, 3))

    def test_entradas_invalidas(self):
        self.assertIsNone(grid_neighbor(CELLS, "inexistente", "down"))
        self.assertIsNone(grid_neighbor(CELLS, "up", "diagonal"))
        self.assertIsNone(grid_neighbor({}, "a", "up"))
