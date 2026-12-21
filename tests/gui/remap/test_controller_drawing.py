"""0.10.19: o desenho do controle usa o SVG do usuário (src/resources/icons/controle_xbox.svg) como base."""
import xml.etree.ElementTree as ET
import unittest
from pathlib import Path

import gui_support

HOME = gui_support.bootstrap()

import cairo  # noqa: E402
from ui.common.button_labels import BUTTON_FUNCTIONS  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.drawing import gamepad as gamepad_art  # noqa: E402

SVG = gui_support.SRC / "resources" / "icons" / "controle_xbox.svg"


def pixel(surface, x, y):
    data = surface.get_data()
    offset = int(y) * surface.get_stride() + int(x) * 4
    b, g, r, _a = data[offset:offset + 4]
    return r, g, b


def render(width=520, height=365, highlight=None, scale=1):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width * scale, height * scale)
    surface.set_device_scale(scale, scale)
    cr = cairo.Context(surface)
    cr.set_source_rgb(0.082, 0.106, 0.141)
    cr.paint()
    gamepad_art.draw_xbox_controller(cr, width, height, highlight)
    return surface


def spot_px(function, width=520, height=365):
    x, y, r = gamepad_art.GAMEPAD_BUTTON_SPOTS[function]
    scale = min(width / gamepad_art.GAMEPAD_DRAWING_W, height / gamepad_art.GAMEPAD_DRAWING_H)
    ox = (width - gamepad_art.GAMEPAD_DRAWING_W * scale) / 2
    oy = (height - gamepad_art.GAMEPAD_DRAWING_H * scale) / 2
    return ox + x * scale, oy + y * scale, r * scale


class ControllerSvg(unittest.TestCase):
    def test_arquivo_do_usuario_esta_no_projeto_e_e_xml_valido(self):
        self.assertTrue(SVG.is_file())
        root = ET.parse(SVG).getroot()
        self.assertTrue(root.tag.endswith("svg"))

    def test_leitura_dos_ids_do_svg(self):
        art = gamepad_art.load_controller_art(SVG)
        self.assertIsNotNone(art)
        self.assertEqual((art["width"], art["height"]), (678.0, 452.0))
        spots = art["spots"]
        self.assertEqual(spots["confirm"][:2], (509.0, 187.0))      # botao-verde
        self.assertEqual(spots["back"][:2], (552.0, 144.0))         # botao-vermelho
        self.assertEqual(spots["close"][:2], (467.0, 144.0))        # botao-azul
        self.assertEqual(spots["edit"][:2], (509.0, 101.5))         # botao-amarelo
        self.assertEqual(spots["select"][:2], (293.0, 143.0))
        self.assertEqual(spots["start"][:2], (384.0, 143.0))
        self.assertEqual(spots["home"][:2], (339.0, 74.0))
        for direction in ("dpad_up", "dpad_down", "dpad_left", "dpad_right"):
            self.assertIn(direction, spots)
        self.assertLess(spots["dpad_up"][1], spots["dpad_down"][1])
        self.assertLess(spots["dpad_left"][0], spots["dpad_right"][0])

    def test_svg_invalido_ou_ausente_devolve_none(self):
        self.assertIsNone(gamepad_art.load_controller_art(Path("/nao/existe.svg")))
        bad = HOME / "ruim.svg"
        bad.write_text("<svg><circle id='botao-verde'/></svg>", encoding="utf-8")
        self.assertIsNone(gamepad_art.load_controller_art(bad))
        bad.write_text("nao e xml", encoding="utf-8")
        self.assertIsNone(gamepad_art.load_controller_art(bad))

    def test_corpo_usa_o_contorno_do_svg_e_destaca_do_fundo(self):
        # 0.10.20: as cores/o painel do SVG foram substituídos pelo ícone no estilo do teclado; o que vem do
        # arquivo agora é a GEOMETRIA (contorno `corpo` + posições dos botões).
        art = gamepad_art.load_controller_art(SVG)
        self.assertGreater(len(art["body"]), 20)
        self.assertEqual(art["body"][0][0], "M")
        self.assertEqual(art["body"][-1][0], "Z")
        surface = render()
        scale = min(520 / gamepad_art.GAMEPAD_DRAWING_W, 365 / gamepad_art.GAMEPAD_DRAWING_H)
        ox = (520 - gamepad_art.GAMEPAD_DRAWING_W * scale) / 2
        oy = (365 - gamepad_art.GAMEPAD_DRAWING_H * scale) / 2
        pad_x, pad_y = gamepad_art.GAMEPAD_ART_PAD[0], gamepad_art.GAMEPAD_ART_PAD[1]
        inside = pixel(surface, ox + (pad_x + 339) * scale, oy + (pad_y + 250) * scale)
        outside = pixel(surface, ox + 6 * scale, oy + (pad_y + 440) * scale)
        self.assertGreater(sum(inside) - sum(outside), 120, "o corpo precisa se destacar do fundo do diálogo")

    def test_realce_do_botao_em_captura(self):
        x, y, r = spot_px("edit")
        probe = (x + r + 0.4 * r, y)
        plain = pixel(render(), *probe)
        marked = pixel(render(highlight="edit"), *probe)
        self.assertNotEqual(plain, marked)
        self.assertGreater(marked[2], marked[0] + 40, "o anel de realce é azul")

    def test_layout_posicoes_do_xbox(self):
        center = gamepad_art.GAMEPAD_DRAWING_W / 2
        self.assertLess(gamepad_art.GAMEPAD_BUTTON_SPOTS["dpad_left"][0], center)
        self.assertGreater(gamepad_art.GAMEPAD_BUTTON_SPOTS["confirm"][0], center)
        self.assertLess(gamepad_art.GAMEPAD_BUTTON_SPOTS["edit"][1], gamepad_art.GAMEPAD_BUTTON_SPOTS["confirm"][1])   # Y acima de A

    def test_tolera_tamanhos_degenerados_e_hidpi(self):
        for size in ((1, 1), (30, 10), (1200, 800)):
            render(size[0], size[1], "confirm")
        render(400, 280, "back", scale=2)

    def test_sem_o_arquivo_nada_e_desenhado_e_a_tela_nao_falha(self):
        """O desenho de reserva saiu; sem o SVG (instalação incompleta) a área fica vazia."""
        original = gamepad_art.CONTROLLER_ART
        gamepad_art.CONTROLLER_ART = None
        try:
            surface = render(highlight="confirm")
            data = bytes(surface.get_data())
            self.assertEqual(len({data[i:i + 4] for i in range(0, len(data), 4)}), 1, "só o fundo")
        finally:
            gamepad_art.CONTROLLER_ART = original

    def test_nenhuma_funcao_do_remapeamento_fica_sem_posicao(self):
        for key, _label in BUTTON_FUNCTIONS:
            self.assertIn(key, gamepad_art.GAMEPAD_BUTTON_SPOTS, key)

    # O SVG instalado pelo empacotamento (antes: texto "icons/controle_xbox.svg" nos scripts): desde a
    # 1.0.0-beta.2 todo arquivo de src/resources/ entra por padrão de nome, conferido rodando os scripts em
    # tests/system/test_packaging_patterns.py e tests/system/test_deb_build.py.
