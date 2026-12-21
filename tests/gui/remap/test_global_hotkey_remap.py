"""0.10.19: grade reencaixada (Voltar | ↑ | Confirmar) e atalho global remapeável na tela Remapear."""
import json
import shutil
import subprocess
import types
import os
import unittest
import unittest.mock

import gui_support

HOME = gui_support.bootstrap()

import cairo  # noqa: E402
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
    "launcher_hotkey_code": 148,
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def box(widget, reference):
    x, y = widget.translate_coordinates(reference, 0, 0)
    return x, y, widget.get_allocated_width(), widget.get_allocated_height()


class Base(unittest.TestCase):
    config = BASE

    def setUp(self):
        gui_support.write_config(HOME, self.config)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.wait_shown(self.e.win)
        self.dialogs = []

    def tearDown(self):
        for d in self.dialogs:
            d.destroy()
        self.e.win.destroy()

    def dialog(self, page="keyboard"):
        d = self.e.build_remap_dialog(page)
        self.dialogs.append(d)
        d.show_all()
        gui_support.wait_shown(d)
        return d


class GridLayout(Base):
    def cells(self):
        return self.e.button_action_cells

    def test_primeira_linha_voltar_seta_cima_confirmar(self):
        c = self.cells()
        self.assertEqual((c["back"], c["dpad_up"], c["confirm"]), ((0, 0), (0, 1), (0, 2)))

    def test_demais_linhas_encaixadas_sem_buracos(self):
        c = self.cells()
        self.assertEqual({k: c[k] for k in ("dpad_left", "dpad_down", "dpad_right")},
                         {"dpad_left": (1, 0), "dpad_down": (1, 1), "dpad_right": (1, 2)})
        self.assertEqual((c["close"], c["edit"], c["select"]), ((2, 0), (2, 1), (2, 2)))
        self.assertEqual(c["launcher_shortcut"][0], 3)
        self.assertEqual(len(c), 10)
        positions = list(c.values())
        self.assertEqual(len(set(positions)), len(positions), "duas ações na mesma célula")

    def test_geometria_na_tela(self):
        e = self.e
        cell = lambda key: box(e.button_action_key_labels[key], e.win)  # noqa: E731
        back, up, confirm = cell("back"), cell("dpad_up"), cell("confirm")
        self.assertEqual(back[1], up[1])
        self.assertEqual(up[1], confirm[1])
        self.assertLess(back[0], up[0])
        self.assertLess(up[0], confirm[0])
        down = cell("dpad_down")
        self.assertEqual(up[0], down[0], "↑ continua acima de ↓")
        self.assertLess(up[1], down[1])

    def test_atalho_global_nao_alarga_a_primeira_coluna(self):
        e = self.e
        back = box(e.button_action_key_labels["back"], e.win)
        up = box(e.button_action_key_labels["dpad_up"], e.win)
        shortcut = box(e.launcher_hotkey_button, e.win)
        self.assertGreater(shortcut[2], 150, "o botão do atalho global é largo")
        self.assertLess(up[0] - back[0], 260, "↑ ficou longe de Voltar: a coluna foi alargada pelo atalho global")
        self.assertEqual(shortcut[0], back[0], "o atalho global começa na mesma borda da 1ª coluna")

    def test_navegacao_entre_voltar_seta_e_confirmar(self):
        e = self.e
        e._focus(e.button_action_key_labels["back"])
        e.navigate_focus("right")
        gui_support.pump(50)
        self.assertIs(e.win.get_focus(), e.button_action_key_labels["dpad_up"])
        e.navigate_focus("right")
        gui_support.pump(50)
        self.assertIs(e.win.get_focus(), e.button_action_key_labels["confirm"])
        e.navigate_focus("down")
        gui_support.pump(50)
        self.assertIs(e.win.get_focus(), e.button_action_key_labels["dpad_right"])

    def test_remapear_desce_para_a_primeira_celula_da_grade(self):
        e = self.e
        e._focus(e.remap_button)
        e.navigate_focus("down")
        gui_support.pump(50)
        self.assertIs(e.win.get_focus(), e.button_action_key_labels["dpad_up"])

    def test_clicar_no_atalho_global_abre_o_remapear_na_linha_do_atalho(self):
        e = self.e
        opened = []
        e.open_remap_dialog = lambda *a, **kw: opened.append(kw.get("focus_function"))
        e.launcher_hotkey_button.clicked()
        self.assertEqual(opened, ["launcher_shortcut"])


class GlobalHotkeyRemap(Base):
    def test_linha_do_atalho_global_na_pagina_do_teclado(self):
        self.dialog()
        self.assertIn(km.GLOBAL_ACTION, self.e.keyboard_capture_buttons)
        self.assertEqual(self.e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label(), "TECLA NITRO")

    def test_atribuir_tecla_global(self):
        e = self.e
        self.dialog()
        self.assertIsNone(e.apply_global_hotkey_capture("F12", 88))
        self.assertEqual(e.hotkey_draft, {"code": 88, "name": "F12", "combo": []})   # 0.10.20: o rascunho ganhou "combo"
        self.assertEqual(e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label(), "F12")

    def test_conflito_com_acao_do_launcher_e_recusado(self):
        e = self.e
        self.dialog()
        error = e.apply_global_hotkey_capture("Return", 28)
        self.assertIn("Confirmar", error)
        self.assertEqual(e.hotkey_draft["code"], 148)

    def test_acao_nao_pode_usar_a_tecla_global_ja_escolhida(self):
        e = self.e
        self.dialog()
        e.apply_global_hotkey_capture("F12", 88)
        error = e.apply_keyboard_capture("edit", "F12")
        self.assertIn("Atalho global", error)
        self.assertEqual(e.keyboard_draft["edit"], "y")

    def test_modificadora_e_codigo_invalido_sao_recusados(self):
        e = self.e
        self.dialog()
        self.assertIsNotNone(e.apply_global_hotkey_capture("Shift_L", 50))
        self.assertIsNotNone(e.apply_global_hotkey_capture("F12", None))
        self.assertEqual(e.hotkey_draft["code"], 148)

    def test_salvar_persiste_codigo_e_nome_e_sai_a_lista_antiga(self):
        e = self.e
        e.keyboard_mouse_active = True
        self.dialog()
        e.apply_global_hotkey_capture("F12", 88)
        self.assertTrue(e.commit_remap_draft())
        saved = json.loads(CONFIG.read_text())
        self.assertEqual((saved["launcher_hotkey_code"], saved["launcher_hotkey_name"]), (88, "F12"))
        self.assertNotIn("launcher_hotkey_codes", saved, "a Nitro antiga não pode continuar abrindo o Launcher")
        self.assertEqual(km.global_hotkey_codes(saved), {88})
        gui_support.pump_until(lambda: e.launcher_hotkey_button.get_label() == "F12", 150)
        self.assertEqual(e.launcher_hotkey_button.get_label(), "F12", "a grade mostra a tecla global escolhida")

    def test_persiste_ao_reabrir_a_janela(self):
        e = self.e
        self.dialog()
        e.apply_global_hotkey_capture("F12", 88)
        e.commit_remap_draft()
        e.win.destroy()
        reopened = cg.Editor()
        try:
            self.assertEqual((reopened.launcher_hotkey_code, reopened.launcher_hotkey_name), (88, "F12"))
        finally:
            reopened.win.destroy()
        self.e = cg.Editor()

    def test_restaurar_padroes_usa_a_tecla_dos_padroes_locais(self):
        """Sem padrões locais volta à Nitro: test_combo_capture.py."""
        example = str(gui_support.SRC.parent / "dev" / "local-defaults.example.json")
        patcher = unittest.mock.patch.dict(os.environ, FASTPAD_LOCAL_DEFAULTS=example)
        patcher.start()
        self.addCleanup(patcher.stop)
        e = self.e
        self.dialog()
        e.apply_global_hotkey_capture("F12", 88)
        e._reset_remap_defaults()
        self.assertEqual(e.hotkey_draft, {"code": 148, "name": "", "combo": []})   # 0.10.20: o rascunho ganhou "combo"
        self.assertEqual(e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label(), "TECLA NITRO")

    def test_cancelar_nao_altera(self):
        e = self.e
        self.dialog()
        e.apply_global_hotkey_capture("F12", 88)
        self.assertEqual(e.launcher_hotkey_code, 148)

    def test_atalho_global_aparece_no_desenho_do_teclado(self):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 760, 360)
        cr = cairo.Context(surface)
        mapping = dict(km.DEFAULT_KEYBOARD_MAPPING)
        keyboard_art.draw_keyboard(cr, 760, 360, {**mapping, km.GLOBAL_ACTION: "F12"}, km.GLOBAL_ACTION, global_label="F12")
        self.assertEqual(keyboard_art.keyboard_extra_keys({**mapping, km.GLOBAL_ACTION: "F12"}, "F12"), [("F12", km.GLOBAL_ACTION)])
        self.assertEqual(keyboard_art.keyboard_extra_keys({**mapping, km.GLOBAL_ACTION: ""}, "TECLA NITRO"), [("TECLA NITRO", km.GLOBAL_ACTION)])
        # uma tecla desenhável (ex.: "p") fica colorida em vez de virar chip
        self.assertEqual(keyboard_art.keyboard_extra_keys({**mapping, km.GLOBAL_ACTION: "p"}, "P"), [])

    def test_ajuda_mostra_o_atalho_global_atual(self):
        e = self.e
        e.keyboard_mapping = dict(km.DEFAULT_KEYBOARD_MAPPING)
        e.launcher_hotkey_code, e.launcher_hotkey_name = 88, "F12"
        d = e.build_help_dialog()
        try:
            texts = []

            def walk(w):
                if isinstance(w, Gtk.Label):
                    texts.append(w.get_text())
                if isinstance(w, Gtk.Container):
                    for child in w.get_children():
                        walk(child)
            walk(d.get_content_area())
            self.assertIn("F12", texts)
        finally:
            d.destroy()

    @unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
    def test_tecla_real_f12_vira_codigo_evdev_88(self):
        e = self.e
        self.dialog()
        GLib.timeout_add(500, lambda: (subprocess.run(["xdotool", "key", "F12"]), False)[1])
        e._begin_global_hotkey_capture()
        self.assertEqual(e.hotkey_draft, {"code": 88, "name": "F12", "combo": []})   # 0.10.20: o rascunho ganhou "combo"

    @unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
    def test_tecla_real_em_conflito_mostra_o_motivo_e_continua_esperando(self):
        e = self.e
        self.dialog()
        # 1ª tecla: Enter (conflito); 2ª: F11 (válida)
        GLib.timeout_add(500, lambda: (subprocess.run(["xdotool", "key", "Return"]), False)[1])
        GLib.timeout_add(1000, lambda: (subprocess.run(["xdotool", "key", "F11"]), False)[1])
        e._begin_global_hotkey_capture()
        self.assertEqual(e.hotkey_draft["name"], "F11")

    def test_rotulo_da_grade_no_modo_teclado_e_no_modo_controle(self):
        e = self.e
        e.keyboard_mouse_active = True
        e.update_button_action_labels()
        self.assertEqual(e.launcher_hotkey_button.get_label(), "TECLA NITRO")
        e.keyboard_mouse_active = False
        e.update_button_action_labels()
        self.assertEqual(e.launcher_hotkey_button.get_label(), "HOME + SELECT + START")
