"""Beta.9: o vizinho de cada item sai da posição dele na tela (`input/spatial.py`)."""
import random
import unittest

from input import spatial
from input.spatial import DIRECTIONS, Area, Rect
from spatial_support import complaint, in_rows, reachable, scattered


class Sorteadas(unittest.TestCase):
    """Disposições aleatórias, com semente fixa: a falha diz qual repetir."""

    def check(self, rects, where):
        for key in rects:
            for direction in DIRECTIONS:
                target = spatial.neighbor(rects, key, direction)
                self.assertIsNone(complaint(rects, key, direction, target), f"{where}: {key} {direction} {rects}")

    def test_itens_espalhados(self):
        for seed in range(300):
            rects = scattered(random.Random(seed), 4 + seed % 20)
            self.check(rects, f"semente {seed}")

    def test_itens_espalhados_sao_alcancaveis(self):
        """Com muitos itens desencontrados, um ou outro pode ser sempre encoberto por vizinhos mais próximos;
        acontece em menos de 1% das disposições. Em linhas (abaixo) e nas telas do programa, nunca."""
        incomplete = []
        for seed in range(300):
            rects = scattered(random.Random(seed), 4 + seed % 20)
            found = [reachable(start, lambda key, way: spatial.neighbor(rects, key, way)) for start in rects]
            if any(seen != set(rects) for seen in found):
                incomplete.append((seed, len(rects)))
        self.assertLess(len(incomplete), 3, incomplete)
        self.assertEqual([item for item in incomplete if item[1] < 16], [])

    def test_em_linhas(self):
        for seed in range(300):
            rects = in_rows(random.Random(seed), 2 + seed % 6)
            self.check(rects, f"semente {seed}")
            found = reachable("0.0", lambda key, way: spatial.neighbor(rects, key, way))
            self.assertEqual(found, set(rects), f"semente {seed}")

    def test_dentro_de_uma_regiao_que_rola(self):
        """Com a lista rolada em qualquer ponto, o caminho é o mesmo e o rodapé só vem depois do último."""
        for seed in range(100):
            rng = random.Random(seed)
            inside = in_rows(rng, 8)
            items = {**{key: ("lista", rect) for key, rect in inside.items()},
                     "topo": (None, Rect(0, 0, 100, 30)), "rodapé": (None, Rect(0, 300, 100, 30))}
            areas = {"lista": Area(Rect(0, 40, 900, 200), None, 0, rng.randrange(0, 300))}
            for key in inside:
                for direction in DIRECTIONS:
                    target = spatial.find(items, areas, key, direction)
                    own = spatial.neighbor(inside, key, direction)
                    outside = {"up": "topo", "down": "rodapé"}.get(direction)
                    self.assertEqual(target, own or outside, f"semente {seed}: {key} {direction}")
            first, last = spatial.find(items, areas, "topo", "down"), spatial.find(items, areas, "rodapé", "up")
            self.assertTrue(first.startswith("0."), first)
            self.assertTrue(last.startswith("7."), last)


    def test_entrar_de_lado_numa_lista_rolada_vai_para_o_item_a_altura_visivel(self):
        """Beta.13 (lacuna achada por uma quebra proposital): a posição de quem entra precisa somar a rolagem. A lista
        rolada 300 px mostra os itens 6 a 9 ao lado do botão; entrar pela direita deve cair no item à vista, não no
        que estaria ali sem a rolagem."""
        inside = {f"item{n}": Rect(0, n * 50, 200, 40) for n in range(20)}
        items = {**{key: ("lista", rect) for key, rect in inside.items()}, "botão": (None, Rect(0, 100, 100, 40))}
        for scroll, expected in ((0, "item2"), (300, "item8"), (600, "item14")):
            areas = {"lista": Area(Rect(200, 0, 300, 400), None, 0, scroll)}
            self.assertEqual(spatial.find(items, areas, "botão", "right"), expected, f"rolagem {scroll}")


class Regras(unittest.TestCase):
    def test_campo_largo_desce_para_o_comeco_da_linha(self):
        rects = {"campo": Rect(0, 0, 600, 30), "a": Rect(0, 40, 80, 30), "b": Rect(260, 40, 80, 30)}
        self.assertEqual(spatial.neighbor(rects, "campo", "down"), "a")

    def test_item_alto_fica_ao_lado_das_duas_linhas(self):
        rects = {"icone": Rect(0, 0, 80, 80), "nome": Rect(100, 0, 300, 36), "comando": Rect(100, 44, 300, 36)}
        self.assertEqual([spatial.neighbor(rects, key, "left") for key in ("nome", "comando")], ["icone"] * 2)
        self.assertIsNone(spatial.neighbor(rects, "nome", "up"))

    def test_comeca_pelo_item_mais_alto_e_mais_a_esquerda(self):
        items = {"c": (None, Rect(0, 80, 50, 20)), "b": (None, Rect(200, 0, 50, 20)), "a": (None, Rect(90, 0, 50, 20))}
        self.assertEqual(spatial.first(items, {}), "a")
        areas = {"lista": Area(Rect(0, 0, 300, 100), None, 0, 500)}
        self.assertEqual(spatial.first({key: ("lista", rect) for key, (_, rect) in items.items()}, areas), "a")
        self.assertIsNone(spatial.first({}, {}))

    def test_no_meio_de_dois_descer_vai_a_direita_e_subir_a_esquerda(self):
        """Linhas deslocadas em meio item, como num teclado: cada um desce para o seu, e subir volta a ele."""
        for error in (-1, 0, 1):            # o arredondamento do tamanho não pode decidir
            above = {f"a{n}": Rect(n * 100, 0, 90, 40) for n in range(4)}
            below = {f"b{n}": Rect(50 + n * 100 + error, 50, 90, 40) for n in range(3)}
            rects = {**above, **below}
            self.assertEqual([spatial.neighbor(rects, f"a{n}", "down") for n in range(3)], ["b0", "b1", "b2"], error)
            self.assertEqual([spatial.neighbor(rects, f"b{n}", "up") for n in range(3)], ["a0", "a1", "a2"], error)

    def test_grade_de_tres_colunas(self):
        rects = {n: Rect(n % 3 * 100, n // 3 * 50, 90, 40) for n in range(11)}
        steps = [(1, "down", 4), (2, "down", 5), (4, "up", 1), (5, "right", None), (0, "left", None),
                 (10, "down", None), (8, "down", 10)]
        self.assertEqual([spatial.neighbor(rects, key, way) for key, way, _ in steps], [to for *_, to in steps])
