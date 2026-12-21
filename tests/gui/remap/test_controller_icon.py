"""0.10.20: novo ícone do controle (estilo do teclado): botões em uso em azul, anel no botão sendo remapeado."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

import cairo  # noqa: E402
from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from ui.common.button_labels import friendly_button_label  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.drawing import gamepad as gamepad_art  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
W, H = 760, 560
BG = (0.082, 0.106, 0.141)


def render(mapping=None, highlight=None, width=W, height=H):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surface)
    cr.set_source_rgb(*BG)
    cr.paint()
    gamepad_art.draw_xbox_controller(cr, width, height, highlight, mapping)
    return surface


def pixel(surface, x, y):
    data = surface.get_data()
    offset = int(y) * surface.get_stride() + int(x) * 4
    b, g, r, _a = data[offset:offset + 4]
    return r, g, b


def where(name, width=W, height=H, dy=0.0, dx=0.0):
    """Pixel (x, y) do botão físico `name` (mais um deslocamento em fração do menor lado)."""
    part = gamepad_art.GAMEPAD_PARTS[name]
    scale = min(width / gamepad_art.GAMEPAD_DRAWING_W, height / gamepad_art.GAMEPAD_DRAWING_H)
    ox = (width - gamepad_art.GAMEPAD_DRAWING_W * scale) / 2
    oy = (height - gamepad_art.GAMEPAD_DRAWING_H * scale) / 2
    side = min(part["w"], part["h"])
    return ox + (part["cx"] + dx * side) * scale, oy + (part["cy"] + dy * side) * scale


def is_blue(rgb):
    r, g, b = rgb
    return b > r + 60 and b > g + 30


def is_dark(rgb):
    return sum(rgb) < 190 and not is_blue(rgb)


class UsedParts(unittest.TestCase):
    def test_mapeamento_padrao_usa_estes_botoes(self):
        used, undrawn = gamepad_art.gamepad_used_parts(DEFAULT_BUTTON_MAPPING)
        self.assertEqual(set(used), {"A", "B", "X", "Y", "SELECT", "START", "HOME", "↑", "↓", "←", "→"})
        self.assertEqual(used["A"], "confirm")
        self.assertEqual(used["HOME"], "home")
        self.assertEqual(undrawn, [])

    def test_mapeamento_personalizado_acende_gatilhos_para_choques_e_analogicos(self):
        mapping = dict(DEFAULT_BUTTON_MAPPING, close=310, edit=311, select=312, start=313, home=317)
        used, undrawn = gamepad_art.gamepad_used_parts(mapping)
        self.assertEqual({k: used[k] for k in ("LB", "RB", "LT", "RT", "L3")},
                         {"LB": "close", "RB": "edit", "LT": "select", "RT": "start", "L3": "home"})
        self.assertNotIn("X", used)
        self.assertEqual(undrawn, [])

    def test_codigo_sem_botao_no_desenho_vai_para_a_lista_de_fora(self):
        used, undrawn = gamepad_art.gamepad_used_parts(dict(DEFAULT_BUTTON_MAPPING, close=306))
        self.assertEqual(undrawn, [("close", 306)])
        self.assertNotIn("X", used)

    def test_todo_codigo_conhecido_tem_botao_desenhado(self):
        for code, name in gamepad_art.BUTTON_NAMES.items():
            self.assertIn(name, gamepad_art.GAMEPAD_PARTS, (code, name))

    def test_valores_invalidos_no_mapeamento_nao_derrubam(self):
        used, undrawn = gamepad_art.gamepad_used_parts({"confirm": "abc", "back": None, "close": 305})
        self.assertEqual(set(used), {"B"})


class Geometry(unittest.TestCase):
    def test_todos_os_botoes_cabem_no_desenho_e_nao_se_sobrepoem(self):
        parts = gamepad_art.GAMEPAD_PARTS
        boxes = {}
        for name, p in parts.items():
            x0, y0, x1, y1 = p["cx"] - p["w"] / 2, p["cy"] - p["h"] / 2, p["cx"] + p["w"] / 2, p["cy"] + p["h"] / 2
            self.assertGreaterEqual(x0, 0, name)
            self.assertGreaterEqual(y0, 0, name)
            self.assertLessEqual(x1, gamepad_art.GAMEPAD_DRAWING_W, name)
            self.assertLessEqual(y1, gamepad_art.GAMEPAD_DRAWING_H, name)
            boxes[name] = (x0, y0, x1, y1)
        names = list(boxes)

        def gap(a, b):
            """Folga entre dois botões (negativa = sobrepostos), respeitando círculo x retângulo."""
            pa, pb = parts[a], parts[b]
            if pa["shape"] == "circle" and pb["shape"] == "circle":
                return ((pa["cx"] - pb["cx"]) ** 2 + (pa["cy"] - pb["cy"]) ** 2) ** 0.5 - pa["w"] / 2 - pb["w"] / 2
            if pa["shape"] == "rect" and pb["shape"] == "rect":
                dx = abs(pa["cx"] - pb["cx"]) - (pa["w"] + pb["w"]) / 2
                dy = abs(pa["cy"] - pb["cy"]) - (pa["h"] + pb["h"]) / 2
                return max(dx, dy)
            circle, rect = (pa, pb) if pa["shape"] == "circle" else (pb, pa)
            nx = min(max(circle["cx"], rect["cx"] - rect["w"] / 2), rect["cx"] + rect["w"] / 2)
            ny = min(max(circle["cy"], rect["cy"] - rect["h"] / 2), rect["cy"] + rect["h"] / 2)
            return ((circle["cx"] - nx) ** 2 + (circle["cy"] - ny) ** 2) ** 0.5 - circle["w"] / 2
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                self.assertGreater(gap(a, b), 0, f"{a} sobrepõe {b}")

    def test_disposicao_de_um_controle_xbox(self):
        p = gamepad_art.GAMEPAD_PARTS
        self.assertLess(p["←"]["cx"], p["→"]["cx"])
        self.assertLess(p["↑"]["cy"], p["↓"]["cy"])
        self.assertLess(p["X"]["cx"], p["B"]["cx"])
        self.assertLess(p["Y"]["cy"], p["A"]["cy"])
        self.assertLess(p["L3"]["cx"], p["R3"]["cx"])
        self.assertLess(p["L3"]["cy"], p["R3"]["cy"])            # analógico esquerdo acima do direito
        self.assertLess(p["LB"]["cx"], p["RB"]["cx"])
        self.assertLess(p["LT"]["cy"], p["LB"]["cy"])            # gatilho acima do para-choque
        self.assertLess(p["SELECT"]["cx"], p["HOME"]["cx"] + 1)
        self.assertLess(p["HOME"]["cx"], p["START"]["cx"])

    def test_rotulos_da_lista_e_do_desenho_sao_os_mesmos(self):
        for code, name in gamepad_art.BUTTON_NAMES.items():
            self.assertEqual(friendly_button_label(code), name, code)

    def test_parser_do_caminho_do_svg(self):
        ops = gamepad_art._parse_svg_path("M 1,2 L 3,4 H 5 V 6 Q 7,8 9,10 Z")
        self.assertEqual([o[0] for o in ops], ["M", "L", "H", "V", "Q", "Z"])
        self.assertEqual(ops[4], ("Q", 7.0, 8.0, 9.0, 10.0))
        self.assertEqual(gamepad_art._parse_svg_path("M 1 2 C 3 4"), [], "comando não suportado -> vazio, sem exceção")
        self.assertEqual(gamepad_art._parse_svg_path("M 1"), [])
        self.assertEqual(gamepad_art._parse_svg_path(None), [])


class Rendering(unittest.TestCase):
    def test_em_uso_azul_sem_uso_escuro(self):
        surface = render(DEFAULT_BUTTON_MAPPING)
        for name in ("A", "B", "X", "Y", "HOME", "↑", "↓", "←", "→"):
            self.assertTrue(is_blue(pixel(surface, *where(name, dy=-0.38))), name)
        for name in ("LB", "RB", "LT", "RT", "L3", "R3"):
            self.assertTrue(is_dark(pixel(surface, *where(name, dy=-0.3))), name)

    def test_botoes_extras_acendem_quando_mapeados(self):
        surface = render(dict(DEFAULT_BUTTON_MAPPING, close=310, edit=313))
        self.assertTrue(is_blue(pixel(surface, *where("LB", dy=-0.3))))
        self.assertTrue(is_blue(pixel(surface, *where("RT", dy=-0.3))))
        self.assertTrue(is_dark(pixel(surface, *where("X", dy=-0.4))), "X deixou de ser usado")
        self.assertTrue(is_dark(pixel(surface, *where("Y", dy=-0.4))), "Y deixou de ser usado")

    def test_anel_fica_no_botao_atribuido_e_nao_no_padrao_da_funcao(self):
        mapping = dict(DEFAULT_BUTTON_MAPPING, close=310)     # "Fechar app" agora é o LB
        plain = render(mapping)
        ring = render(mapping, "close")
        probe_lb = where("LB", dx=0.0, dy=0.0)
        part = gamepad_art.GAMEPAD_PARTS["LB"]
        scale = min(W / gamepad_art.GAMEPAD_DRAWING_W, H / gamepad_art.GAMEPAD_DRAWING_H)
        edge = (probe_lb[0], probe_lb[1] - (part["h"] / 2 + 6) * scale)    # acima da borda do LB, onde o anel passa
        self.assertNotEqual(pixel(plain, *edge), pixel(ring, *edge))
        self.assertGreater(pixel(ring, *edge)[2], pixel(ring, *edge)[0] + 40, "anel azul")
        x_part = gamepad_art.GAMEPAD_PARTS["X"]
        x_edge = (where("X")[0] + (x_part["w"] / 2 + 6) * scale, where("X")[1])
        self.assertEqual(pixel(plain, *x_edge), pixel(ring, *x_edge), "o X (posição padrão) não ganha anel")

    def test_sem_destaque_nao_ha_anel(self):
        part = gamepad_art.GAMEPAD_PARTS["A"]
        scale = min(W / gamepad_art.GAMEPAD_DRAWING_W, H / gamepad_art.GAMEPAD_DRAWING_H)
        edge = (where("A")[0] + (part["w"] / 2 + 6) * scale, where("A")[1])
        self.assertNotEqual(pixel(render(None, None), *edge), pixel(render(None, "confirm"), *edge))

    def test_funcao_desconhecida_no_destaque_nao_quebra(self):
        render(None, "nao-existe")
        render({"confirm": 306}, "confirm")      # destacada mas sem botão desenhado

    def test_corpo_destaca_do_fundo_do_dialogo(self):
        surface = render()
        scale = min(W / gamepad_art.GAMEPAD_DRAWING_W, H / gamepad_art.GAMEPAD_DRAWING_H)
        ox = (W - gamepad_art.GAMEPAD_DRAWING_W * scale) / 2
        oy = (H - gamepad_art.GAMEPAD_DRAWING_H * scale) / 2
        inside = pixel(surface, ox + (gamepad_art.GAMEPAD_ART_PAD[0] + 339) * scale, oy + (gamepad_art.GAMEPAD_ART_PAD[1] + 250) * scale)
        self.assertGreater(sum(inside), sum(int(c * 255) for c in BG) + 120)

    def test_chip_para_botao_mapeado_que_o_desenho_nao_tem(self):
        base = render(DEFAULT_BUTTON_MAPPING)
        with_chip = render(dict(DEFAULT_BUTTON_MAPPING, close=306))
        scale = min(W / gamepad_art.GAMEPAD_DRAWING_W, H / gamepad_art.GAMEPAD_DRAWING_H)
        oy = (H - gamepad_art.GAMEPAD_DRAWING_H * scale) / 2
        y = oy + (gamepad_art.GAMEPAD_DRAWING_H - 21) * scale
        x = (W - gamepad_art.GAMEPAD_DRAWING_W * scale) / 2 + 40 * scale
        self.assertNotEqual(pixel(base, x, y), pixel(with_chip, x, y))
        self.assertTrue(is_blue(pixel(with_chip, x, y)))

    def test_tamanhos_degenerados_e_hidpi(self):
        for size in ((1, 1), (30, 10), (1500, 900)):
            render(DEFAULT_BUTTON_MAPPING, "confirm", *size)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 800, 600)
        surface.set_device_scale(2, 2)
        gamepad_art.draw_xbox_controller(cairo.Context(surface), 400, 300, "back", DEFAULT_BUTTON_MAPPING)


class InDialog(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, {
            "config_version": 11, "any_controller": True, "confirm_before_launch": True, "debug_logging": False,
            "default_application": "App", "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
            "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {}})
        self.e = cg.Editor()
        gui_support.pump(300)

    def tearDown(self):
        self.e.win.destroy()

    def test_o_dialogo_desenha_o_rascunho_atual_e_redesenha_ao_mudar(self):
        dialog = self.e.build_remap_dialog("gamepad")
        try:
            dialog.show_all()
            gui_support.pump(400)
            area = self.e.remap_drawing
            self.assertGreaterEqual(area.get_size_request()[0], 540)

            def snapshot():
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 540, 400)
                cr = cairo.Context(surface)
                cr.set_source_rgb(*BG)
                cr.paint()
                class Area:
                    get_allocated_width = staticmethod(lambda: 540)
                    get_allocated_height = staticmethod(lambda: 400)
                self.e._draw_gamepad(Area, cr)
                return surface
            before = pixel(snapshot(), *where("LB", 540, 400, dy=-0.3))
            self.e.remap_draft["close"] = 310          # o usuário captura o LB para "Fechar aplicativo"
            after = pixel(snapshot(), *where("LB", 540, 400, dy=-0.3))
            self.assertTrue(is_dark(before))
            self.assertTrue(is_blue(after))
        finally:
            dialog.destroy()
