"""0.10.17: diálogos com a MESMA escala de espaçamento da janela de configurações + desenho do controle."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

import cairo  # noqa: E402
from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.common import dialogs  # noqa: E402
from ui.components.text_field import TextField  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.drawing import gamepad as gamepad_art  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def pixel(surface, x, y):
    data = surface.get_data()
    stride = surface.get_stride()
    offset = int(y) * stride + int(x) * 4
    b, g, r, _a = data[offset:offset + 4]
    return r, g, b


class Dialogs(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.editor = cg.Editor()
        gui_support.wait_shown(self.editor.win)
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.destroy()
        self.editor.win.destroy()

    def shown(self, dialog):
        self.dialogs.append(dialog)
        dialog.show_all()
        gui_support.wait_shown(dialog)
        return dialog

    def remap(self):
        return self.shown(self.editor.build_remap_dialog())

    def app(self):
        return self.shown(self.editor.build_app_dialog(("Heroic", "/usr/bin/heroic", "--console"), {}))

    # --- espaçamento
    def test_conteudo_dos_dialogos_usa_a_escala_unica(self):
        for dialog in (self.remap(), self.app()):
            area = dialog.get_content_area()
            self.assertEqual(area.get_border_width(), cg.UI_GAP_L, dialog.get_title())
            self.assertEqual(area.get_spacing(), dialogs.UI_GAP_M, dialog.get_title())
            actions = dialog.get_action_area()
            self.assertEqual(actions.get_spacing(), cg.UI_GAP_S)
            self.assertEqual(actions.get_margin_bottom(), cg.UI_GAP_L)

    def test_botoes_de_acao_alinhados_a_borda_direita_do_conteudo(self):
        for dialog in (self.remap(), self.app()):
            content_right = max(c.translate_coordinates(dialog, 0, 0)[0] + c.get_allocated_width()
                                for c in dialog.get_content_area().get_children())
            buttons = dialog.get_action_area().get_children()
            last = buttons[-1]
            right = last.translate_coordinates(dialog, 0, 0)[0] + last.get_allocated_width()
            self.assertEqual(right, content_right, f"{dialog.get_title()}: botões fora do alinhamento")
            first = buttons[0]
            gap = (last.translate_coordinates(dialog, 0, 0)[0]
                   - (first.translate_coordinates(dialog, 0, 0)[0] + first.get_allocated_width()))
            self.assertEqual(gap, cg.UI_GAP_S, "espaço entre Cancelar e Salvar")

    def test_margem_esquerda_e_direita_iguais_entre_remapear_e_editor(self):
        insets = {}
        for name, dialog in (("remap", self.remap()), ("app", self.app())):
            area = dialog.get_content_area()
            children = area.get_children()
            first = children[0]
            x = first.translate_coordinates(dialog, 0, 0)[0]
            insets[name] = x
        self.assertEqual(insets["remap"], insets["app"], insets)

    def test_titulos_dos_dialogos_usam_o_estilo_de_titulo_das_secoes(self):
        remap = self.remap()
        title = self.editor.remap_title          # 0.10.18: título + alternador Teclado/Controle na mesma linha
        self.assertTrue(title.get_style_context().has_class("settings-title"))
        app = self.app()
        titles = [w for w in app.get_content_area().get_children()
                  if isinstance(w, Gtk.Label) and w.get_style_context().has_class("settings-title")]
        self.assertEqual(len(titles), 1)

    def test_lista_de_remapeamento_nao_encosta_nas_bordas(self):
        remap = self.remap()
        for page_name in ("gamepad", "keyboard"):
            self.editor.remap_stack.set_visible_child_name(page_name)
            gui_support.pump(200)
            self.check_list_margins(self.editor.remap_stack.get_visible_child())

    def check_list_margins(self, page):
        scroll = next(w for w in page.get_children() if isinstance(w, Gtk.ScrolledWindow))
        grid = scroll.get_child().get_child()
        first_label = grid.get_child_at(0, 0)
        gap = first_label.translate_coordinates(scroll, 0, 0)[0]
        self.assertGreaterEqual(gap, dialogs.UI_GAP_M)
        button = grid.get_child_at(1, 0)
        right_gap = scroll.get_allocated_width() - (button.translate_coordinates(scroll, 0, 0)[0] + button.get_allocated_width())
        self.assertGreaterEqual(right_gap, dialogs.UI_GAP_M - 1)

    def test_campos_do_editor_agrupam_rotulo_e_entrada(self):
        app = self.app()
        # o grupo do nome fica ao lado do ícone (beta.7); os outros, direto no diálogo
        groups = [entry.get_parent() for entry in app.app_dialog_parts["fields"]]
        self.assertEqual(len(groups), 3)
        for group in groups:
            self.assertEqual([type(child) for child in group.get_children()], [Gtk.Label, TextField])
            self.assertEqual(group.get_spacing(), dialogs.UI_GAP_XS)

    def test_ajuda_captura_e_demais_sao_o_dialogo_comum(self):
        """Beta.13: confere os diálogos abertos, não a chamada `Dialog(` no código. O diálogo comum é o que traz o
        cabeçalho escuro, a escala de espaçamento e o acompanhamento do ponteiro escondido."""
        from ui.components.dialog import Dialog
        self.assertIsInstance(self.shown(self.editor.build_help_dialog()), Dialog)
        self.assertIsInstance(self.remap(), Dialog)
        self.assertIsInstance(self.app(), Dialog)
        self.assertIs(self.app().get_transient_for(), self.editor.win)
        seen = []
        self.dialogs.append(self.editor.prepare_remap_dialog())

        def answer(name):
            dialog = getattr(self.editor, name, None)
            try:
                seen.append(isinstance(dialog, Dialog) and dialog.get_mapped())
            finally:
                if dialog is not None:
                    dialog.response(Gtk.ResponseType.CANCEL)
        GLib.timeout_add(200, answer, "capture_dialog")
        self.editor._begin_button_capture("confirm")
        GLib.timeout_add(200, answer, "keyboard_capture_dialog")
        self.editor._begin_keyboard_capture("confirm")
        self.assertEqual(seen, [True, True], "as duas capturas abrem o diálogo comum, à vista")

    # --- estados
    def test_dialogos_nao_mudam_de_tamanho_com_a_janela_inativa(self):
        from test_state_geometry import all_widgets, snapshot
        for dialog in (self.remap(), self.app()):
            widgets = all_widgets(dialog)
            before = snapshot(widgets)
            dialog.set_state_flags(Gtk.StateFlags.BACKDROP, False)
            gui_support.pump(150)
            changed = [(type(w).__name__, a, b) for w, a, b in zip(widgets, before, snapshot(widgets)) if a != b]
            self.assertEqual(changed, [], f"{dialog.get_title()}: {changed[:5]}")

    # --- desenho
    def render(self, highlight=None, width=440, height=250):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        cr = cairo.Context(surface)
        cr.set_source_rgb(0.082, 0.106, 0.141)
        cr.paint()
        gamepad_art.draw_xbox_controller(cr, width, height, highlight)
        return surface

    def spot(self, key, width=440, height=250):
        scale = min(width / gamepad_art.GAMEPAD_DRAWING_W, height / gamepad_art.GAMEPAD_DRAWING_H)
        ox = (width - gamepad_art.GAMEPAD_DRAWING_W * scale) / 2
        oy = (height - gamepad_art.GAMEPAD_DRAWING_H * scale) / 2
        x, y, r = gamepad_art.GAMEPAD_BUTTON_SPOTS[key]
        return ox + x * scale, oy + y * scale, r * scale

    def test_botoes_em_uso_sao_azuis_e_os_sem_uso_sao_escuros(self):
        # 0.10.20: o ícone do controle segue a linguagem do teclado (azul = em uso). Antes os botões de
        # face tinham as cores do Xbox (verde/vermelho/azul/amarelo).
        surface = self.render()
        for key in ("confirm", "back", "close", "edit"):
            x, y, radius = self.spot(key)
            r, g, b = pixel(surface, x, y - 0.7 * radius)                    # dentro do botão, acima da letra
            self.assertTrue(b > r + 60 and b > g + 30, (key, (r, g, b)))
        unused = dict(DEFAULT_BUTTON_MAPPING, close=310)               # X deixa de ser usado (vira LB)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 440, 250)
        cr = cairo.Context(surface)
        cr.set_source_rgb(0.082, 0.106, 0.141)
        cr.paint()
        gamepad_art.draw_xbox_controller(cr, 440, 250, None, unused)
        x, y, radius = self.spot("close")        # o ponto do X (posição do botão físico X)
        r, g, b = pixel(surface, x, y - 0.7 * radius)
        self.assertLess(b, 70, (r, g, b))

    def test_layout_xbox_stick_esquerdo_acima_do_dpad_e_stick_direito_embaixo(self):
        self.assertLess(self.spot("dpad_up")[1], self.spot("dpad_down")[1])
        # D-pad à esquerda do centro, botões de face à direita
        centro = 440 / 2
        self.assertLess(self.spot("dpad_left")[0], centro)        # D-pad na metade esquerda
        self.assertGreater(self.spot("confirm")[0], centro)       # A/B/X/Y na metade direita

    def test_corpo_do_controle_e_preenchido_e_destaca_do_painel(self):
        # 0.10.19: o corpo (preto, do SVG do usuário) fica sobre um painel; mede contra o painel, não
        # contra o fundo do diálogo (que é quase preto de propósito).
        surface = self.render()
        width, height = 440, 250
        scale = min(width / gamepad_art.GAMEPAD_DRAWING_W, height / gamepad_art.GAMEPAD_DRAWING_H)
        ox = (width - gamepad_art.GAMEPAD_DRAWING_W * scale) / 2
        oy = (height - gamepad_art.GAMEPAD_DRAWING_H * scale) / 2
        pad_x, pad_y = gamepad_art.GAMEPAD_ART_PAD[0], gamepad_art.GAMEPAD_ART_PAD[1]
        body = pixel(surface, ox + (pad_x + 339) * scale, oy + (pad_y + 250) * scale)      # dentro do corpo
        outside = pixel(surface, ox + 6 * scale, oy + (pad_y + 440) * scale)               # fora do controle
        self.assertGreater(sum(body) - sum(outside), 120)

    def test_realce_aparece_somente_quando_pedido(self):
        x, y, r = self.spot("edit")
        probe = (x + r + 5.2, y)
        plain = pixel(self.render(None), *probe)
        marked = pixel(self.render("edit"), *probe)
        self.assertNotEqual(plain, marked)
        self.assertGreater(marked[2], marked[0] + 40, "o anel de realce é azul")

    def test_desenho_tolera_tamanhos_degenerados(self):
        for size in ((1, 1), (20, 10), (1200, 700)):
            self.render("confirm", *size)

    def test_realce_acompanha_a_captura_de_botao(self):
        e = self.editor
        dialog = self.remap()
        e.active_remap_dialog = dialog
        seen = []

        def respond():
            seen.append(e.remap_highlight)
            e.capture_dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(300, respond)
        e._begin_button_capture("confirm")
        self.assertEqual(seen, ["confirm"])
        self.assertIsNone(e.remap_highlight, "o realce deve sumir ao terminar a captura")

    def test_dialogo_do_editor_devolve_valores_ao_salvar(self):
        e = self.editor
        GLib.timeout_add(400, lambda: (e.active_app_dialog.response(Gtk.ResponseType.OK), False)[1])
        result = e.app_dialog(("Heroic", "/usr/bin/heroic", "--console"), {"autostart_on_connect": True})
        self.assertEqual((result["name"], result["command"], result["arguments"]),
                         ("Heroic", "/usr/bin/heroic", "--console"))
        self.assertTrue(result["autostart_on_connect"])
        GLib.timeout_add(400, lambda: (e.active_app_dialog.response(Gtk.ResponseType.CANCEL), False)[1])
        self.assertIsNone(e.app_dialog(("x", "y", "z"), {}))
