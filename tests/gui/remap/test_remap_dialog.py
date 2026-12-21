"""0.10.18: Remapear com alternador Teclado/Controle (abre no modo em uso), captura de tecla e persistência."""
import json
import shutil
import subprocess
import unittest

import gui_support

HOME = gui_support.bootstrap()

import cairo  # noqa: E402
from ui.common.button_labels import BUTTON_FUNCTIONS  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.drawing import keyboard as keyboard_art  # noqa: E402
from input import keyboard as km  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = HOME / ".config" / "fastpad" / "config.json"
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def pixel(surface, x, y):
    data = surface.get_data()
    offset = int(y) * surface.get_stride() + int(x) * 4
    b, g, r, _a = data[offset:offset + 4]
    return r, g, b


class Remap(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        gui_support.wait_shown(self.e.win)
        self.dialogs = []

    def tearDown(self):
        for d in self.dialogs:
            d.destroy()
        self.e.win.destroy()

    def dialog(self, **kwargs):
        d = self.e.build_remap_dialog(**kwargs)
        self.dialogs.append(d)
        d.show_all()
        gui_support.wait_shown(d)
        return d

    # --- abre no modo em uso
    def test_abre_no_modo_teclado_quando_o_teclado_esta_em_uso(self):
        self.e.keyboard_mouse_active = True
        d = self.dialog()
        self.assertEqual(self.e.remap_stack.get_visible_child_name(), "keyboard")

    def test_abre_no_modo_controle_quando_o_controle_esta_em_uso(self):
        self.e.keyboard_mouse_active = False
        d = self.dialog()
        self.assertEqual(self.e.remap_stack.get_visible_child_name(), "gamepad")

    def test_alternador_troca_de_pagina(self):
        self.e.keyboard_mouse_active = True
        self.dialog()
        self.assertEqual(self.e.remap_stack.get_visible_child_name(), "keyboard")
        self.e.remap_switch_buttons["gamepad"].set_active(True)
        gui_support.pump_until(lambda: self.e.remap_stack.get_visible_child_name() == "gamepad", 150)
        self.assertEqual(self.e.remap_stack.get_visible_child_name(), "gamepad")
        self.e.remap_switch_buttons["keyboard"].set_active(True)
        gui_support.pump_until(lambda: self.e.remap_stack.get_visible_child_name() == "keyboard", 150)
        self.assertEqual(self.e.remap_stack.get_visible_child_name(), "keyboard")

    def test_alternador_tem_os_dois_botoes_com_nomes_claros(self):
        self.dialog()
        self.assertEqual(self.e.remap_switch_buttons["keyboard"].get_label(), "Teclado")
        self.assertEqual(self.e.remap_switch_buttons["gamepad"].get_label(), "Controle")

    def test_paginas_tem_as_listas_completas(self):
        self.dialog()
        # 0.10.19: além das 9 ações há a linha do atalho global
        self.assertEqual(set(self.e.keyboard_capture_buttons), set(km.KEYBOARD_ACTION_NAMES) | {km.GLOBAL_ACTION})
        self.assertEqual(set(self.e.remap_capture_buttons), {k for k, _ in BUTTON_FUNCTIONS})

    def test_lista_de_teclado_mostra_as_teclas_atuais(self):
        self.dialog()
        shown = {a: b.get_label() for a, b in self.e.keyboard_capture_buttons.items()}
        self.assertEqual(shown["confirm"], "ENTER")
        self.assertEqual(shown["back"], "ESC")
        self.assertEqual(shown["edit"], "Y")
        self.assertEqual(shown["up"], "↑")

    def test_botao_ativo_do_alternador_fica_azul_em_qualquer_estado(self):
        """Marcado + com foco ficava cinza (button:focus vencia button:checked). Mede o botão realmente
        ativo, depois de trocar de página de verdade, nos estados que ele pode ter."""
        self.dialog()
        extra = [Gtk.StateFlags.NORMAL, Gtk.StateFlags.FOCUSED, Gtk.StateFlags.PRELIGHT, Gtk.StateFlags.BACKDROP,
                 Gtk.StateFlags.FOCUSED | Gtk.StateFlags.BACKDROP]
        for page in ("gamepad", "keyboard", "gamepad"):
            self.e.remap_switch_buttons[page].set_active(True)
            gui_support.pump(200)            # a cor do botão é desenhada depois da troca: espera fixa
            self.assertEqual(self.e.remap_stack.get_visible_child_name(), page)
            button = self.e.remap_switch_buttons[page]
            self.assertTrue(button.get_active())
            context = button.get_style_context()
            for flags in extra:
                color = context.get_background_color(button.get_state_flags() | flags)
                self.assertEqual((round(color.red * 255), round(color.green * 255), round(color.blue * 255)),
                                 (0x1d, 0x4e, 0xd8), f"{page} {flags}")

    def test_apenas_um_botao_do_alternador_fica_marcado(self):
        self.dialog()
        for page in ("gamepad", "keyboard", "gamepad", "keyboard"):
            self.e.remap_switch_buttons[page].set_active(True)
            gui_support.pump(100)
            active = [n for n, b in self.e.remap_switch_buttons.items() if b.get_active()]
            self.assertEqual(active, [page])

    def test_clicar_no_botao_ja_marcado_nao_o_desmarca(self):
        self.dialog()
        active = self.e.remap_switch_buttons[self.e.remap_page]
        active.set_active(False)
        gui_support.pump(100)
        self.assertTrue(active.get_active(), "um dos dois deve ficar sempre marcado")

    # --- captura
    def test_atribuir_tecla_atualiza_rascunho_e_botao(self):
        self.dialog()
        self.assertIsNone(self.e.apply_keyboard_capture("edit", "E"))
        self.assertEqual(self.e.keyboard_draft["edit"], "e")
        self.assertEqual(self.e.keyboard_capture_buttons["edit"].get_label(), "E")

    def test_tecla_ja_usada_e_recusada_com_mensagem(self):
        self.dialog()
        error = self.e.apply_keyboard_capture("edit", "Return")
        self.assertIn("Confirmar", error)
        self.assertEqual(self.e.keyboard_draft["edit"], "y")

    def test_modificadoras_sao_recusadas(self):
        self.dialog()
        self.assertIsNotNone(self.e.apply_keyboard_capture("edit", "Shift_L"))

    def test_a_propria_tecla_e_aceita(self):
        self.dialog()
        self.assertIsNone(self.e.apply_keyboard_capture("edit", "y"))

    def test_realce_acompanha_a_captura_de_tecla(self):
        d = self.dialog()
        seen = []

        def respond():
            seen.append(self.e.keyboard_highlight)
            self.e.keyboard_capture_dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(300, respond)
        self.e._begin_keyboard_capture("edit")
        self.assertEqual(seen, ["edit"])
        self.assertIsNone(self.e.keyboard_highlight)

    @unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
    def test_tecla_real_pressionada_durante_a_captura_e_atribuida(self):
        self.dialog()
        GLib.timeout_add(500, lambda: (subprocess.run(["xdotool", "key", "e"]), False)[1])
        self.e._begin_keyboard_capture("edit")
        self.assertEqual(self.e.keyboard_draft["edit"], "e")

    @unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
    def test_esc_pode_ser_atribuido_sem_fechar_o_dialogo_de_captura(self):
        self.dialog()
        self.e.keyboard_draft["back"] = "BackSpace"          # libera Esc
        GLib.timeout_add(500, lambda: (subprocess.run(["xdotool", "key", "Escape"]), False)[1])
        self.e._begin_keyboard_capture("edit")
        self.assertEqual(self.e.keyboard_draft["edit"], "Escape")

    # --- salvar
    def test_salvar_persiste_no_config_e_atualiza_a_grade(self):
        e = self.e
        e.keyboard_mouse_active = True
        self.dialog()
        e.apply_keyboard_capture("edit", "e")
        e.apply_keyboard_capture("settings", "F2")
        self.assertTrue(e.commit_remap_draft())
        saved = json.loads(CONFIG.read_text())["keyboard_mapping"]
        self.assertEqual((saved["edit"], saved["settings"]), ("e", "F2"))
        gui_support.pump_until(lambda: e.button_action_key_labels["edit"].get_label() == "E", 150)
        self.assertEqual(e.button_action_key_labels["edit"].get_label(), "E")
        self.assertEqual(e.button_action_key_labels["select"].get_label(), "F2")
        e.win.destroy()
        reopened = cg.Editor()
        try:
            self.assertEqual(reopened.keyboard_mapping["edit"], "e")
        finally:
            reopened.win.destroy()
        self.e = cg.Editor()

    def test_cancelar_nao_altera_o_mapeamento(self):
        e = self.e
        self.dialog()
        e.apply_keyboard_capture("edit", "e")
        self.assertEqual(e.keyboard_mapping["edit"], "y")
        self.assertNotIn("keyboard_mapping", {k: v for k, v in json.loads(CONFIG.read_text()).items()
                                              if v != km.DEFAULT_KEYBOARD_MAPPING})

    def test_restaurar_padroes_vale_para_a_pagina_visivel(self):
        e = self.e
        e.keyboard_mouse_active = True
        self.dialog()
        e.apply_keyboard_capture("edit", "e")
        e.remap_draft["confirm"] = 305
        e._reset_remap_defaults()
        self.assertEqual(e.keyboard_draft, km.DEFAULT_KEYBOARD_MAPPING)
        self.assertEqual(e.keyboard_capture_buttons["edit"].get_label(), "Y")
        self.assertEqual(e.remap_draft["confirm"], 305, "o rascunho do controle não pode mudar")

    # --- o controle continua funcionando
    def test_remapeamento_do_controle_continua_sendo_salvo(self):
        e = self.e
        e.keyboard_mouse_active = False
        self.dialog()
        e.remap_draft["confirm"], e.remap_draft["back"] = 305, 304
        self.assertTrue(e.commit_remap_draft())
        self.assertEqual(e.button_mapping["confirm"], 305)

    # --- desenho do teclado
    def render(self, mapping, highlight=None, width=760, height=360):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        cr = cairo.Context(surface)
        cr.set_source_rgb(0.082, 0.106, 0.141)
        cr.paint()
        keyboard_art.draw_keyboard(cr, width, height, mapping, highlight)
        return surface

    def key_center(self, name, width=760, height=360):
        rects = keyboard_art.keyboard_layout_rects()
        (x, y, w, h), _label = rects[name]
        scale = min(width / keyboard_art.KEYBOARD_DRAWING_W, height / keyboard_art.KEYBOARD_DRAWING_H)
        ox = (width - keyboard_art.KEYBOARD_DRAWING_W * scale) / 2
        oy = (height - keyboard_art.KEYBOARD_DRAWING_H * scale) / 2
        return ox + (x + w / 2) * scale, oy + (y + 4) * scale

    def test_teclas_mapeadas_ficam_azuis_e_as_demais_escuras(self):
        surface = self.render(km.DEFAULT_KEYBOARD_MAPPING)
        x, y = self.key_center("Return")
        r, g, b = pixel(surface, x - 20, y)
        self.assertTrue(b > r + 60 and b > g, f"ENTER deveria estar destacada: {(r, g, b)}")
        x, y = self.key_center("q")
        r, g, b = pixel(surface, x - 8, y)
        self.assertTrue(b < 90, f"Q não está mapeada: {(r, g, b)}")

    def test_mudar_o_mapeamento_muda_quais_teclas_destacam(self):
        mapping = dict(km.DEFAULT_KEYBOARD_MAPPING, edit="e")
        surface = self.render(mapping)
        ex, ey = self.key_center("e")
        yx, yy = self.key_center("y")
        self.assertGreater(pixel(surface, ex - 12, ey)[2], pixel(surface, yx - 12, yy)[2] + 40)

    def ring_probe(self, name, width=760, height=360):
        """Ponto sobre o anel de realce (5 px de projeto acima do topo da tecla)."""
        (x, y, w, _h), _label = keyboard_art.keyboard_layout_rects()[name]
        scale = min(width / keyboard_art.KEYBOARD_DRAWING_W, height / keyboard_art.KEYBOARD_DRAWING_H)
        ox = (width - keyboard_art.KEYBOARD_DRAWING_W * scale) / 2
        oy = (height - keyboard_art.KEYBOARD_DRAWING_H * scale) / 2
        return ox + (x + w / 2) * scale, oy + (y - 5) * scale

    def test_realce_da_tecla_em_captura(self):
        x, y = self.ring_probe("y")
        plain = pixel(self.render(km.DEFAULT_KEYBOARD_MAPPING), x, y)
        marked = pixel(self.render(km.DEFAULT_KEYBOARD_MAPPING, "edit"), x, y)
        self.assertNotEqual(plain, marked)
        self.assertGreater(marked[2], marked[0] + 40, "o anel de realce é azul")

    def test_layout_tem_setas_em_t_invertido_e_barra_de_espaco_larga(self):
        rects = keyboard_art.keyboard_layout_rects()
        up, down, left, right = (rects[k][0] for k in ("Up", "Down", "Left", "Right"))
        self.assertEqual(up[0], down[0])
        self.assertLess(up[1], down[1])
        self.assertEqual(left[1], down[1])
        self.assertLess(left[0], down[0])
        self.assertLess(down[0], right[0])
        self.assertGreater(rects["space"][0][2], 5 * rects["q"][0][2] * 0.9)

    def test_tecla_fora_do_desenho_aparece_como_chip(self):
        mapping = dict(km.DEFAULT_KEYBOARD_MAPPING, settings="F2")
        extras = keyboard_art.keyboard_extra_keys(mapping)
        self.assertEqual(extras, [("F2", "settings")])
        self.render(mapping)       # não pode levantar exceção

    def test_desenho_tolera_tamanhos_degenerados(self):
        for size in ((1, 1), (30, 10), (1400, 800)):
            self.render(km.DEFAULT_KEYBOARD_MAPPING, "confirm", *size)
