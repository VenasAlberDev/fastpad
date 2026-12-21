"""0.10.20: a tela Remapear capta COMBINAÇÕES (Ctrl+Alt+L...) para o atalho global, as grava e as exibe."""
import json
import shutil
import subprocess
import unittest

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
CTRL, ALT, SHIFT, SUPER, KEY_L = 29, 56, 42, 125, 36   # 0.12.0: era L (38), que no Cinnamon trava a tela e agora é recusado; J (36) é livre


def xdotool_later(ms, *keys):
    GLib.timeout_add(ms, lambda: (subprocess.run(["xdotool", "key", *keys]), False)[1])


class Base(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.wait_shown(self.e.win)
        self.dialogs = []

    def tearDown(self):
        for d in self.dialogs:
            d.destroy()
        self.e.win.destroy()

    def dialog(self):
        self.e.keyboard_mouse_active = True
        d = self.e.build_remap_dialog("keyboard")
        self.dialogs.append(d)
        d.show_all()
        gui_support.wait_shown(d)
        return d


class CombinationDraft(Base):
    def test_ctrl_alt_l_vira_combinacao_no_rascunho(self):
        self.dialog()
        error = self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True, "alt": True})
        self.assertIsNone(error)
        self.assertEqual(self.e.hotkey_draft, {"code": KEY_L, "name": "j", "combo": [CTRL, ALT, KEY_L]})
        self.assertEqual(self.e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label(), "CTRL + ALT + J")

    def test_sem_modificadora_continua_sendo_uma_tecla_unica(self):
        self.dialog()
        self.assertIsNone(self.e.apply_global_hotkey_capture("F12", 88, {}))
        self.assertEqual(self.e.hotkey_draft, {"code": 88, "name": "F12", "combo": []})

    def test_trocar_de_combinacao_para_tecla_unica_limpa_a_combinacao(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True})
        self.e.apply_global_hotkey_capture("F12", 88, {})
        self.assertEqual(self.e.hotkey_draft["combo"], [])

    def test_combinacao_nao_conflita_com_a_tecla_do_launcher_mas_a_tecla_unica_sim(self):
        self.dialog()
        # "x" fecha o aplicativo no Launcher; Ctrl+Alt+X como atalho global é outra coisa e é aceita
        # (0.12.0: era Ctrl+X, que agora é recusado por ser o "recortar" de todos os aplicativos)
        self.assertIsNone(self.e.apply_global_hotkey_capture("x", 45, {"ctrl": True, "alt": True}))
        self.assertIsNotNone(self.e.apply_global_hotkey_capture("x", 45, {}))

    def test_combinacao_so_de_modificadoras_e_recusada(self):
        self.dialog()
        self.assertIsNotNone(self.e.apply_global_hotkey_capture("Control_L", CTRL, {"ctrl": True}))
        self.assertEqual(self.e.hotkey_draft["combo"], [])

    def test_com_combinacao_global_as_acoes_do_launcher_podem_usar_a_tecla_principal(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True, "alt": True})
        self.assertIsNone(self.e.apply_keyboard_capture("edit", "j"))      # "l" livre: o atalho é Ctrl+Alt+J

    def test_desenho_do_teclado_mostra_a_combinacao_num_chip_sem_marcar_tecla(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True, "alt": True})
        draft = dict(self.e.keyboard_draft)
        draft[km.GLOBAL_ACTION] = ""
        self.assertEqual(keyboard_art.keyboard_extra_keys(draft, "CTRL + ALT + J"), [("CTRL + ALT + J", km.GLOBAL_ACTION)])
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 760, 360)
        keyboard_art.draw_keyboard(cairo.Context(surface), 760, 360, draft, km.GLOBAL_ACTION, global_label="CTRL + ALT + J")


class CombinationPersistence(Base):
    def test_salvar_grava_a_combinacao_e_limpa_a_lista_antiga(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True, "alt": True})
        self.assertTrue(self.e.commit_remap_draft())
        saved = json.loads(CONFIG.read_text())
        self.assertEqual(saved["launcher_hotkey_combo"], [CTRL, ALT, KEY_L])
        self.assertEqual((saved["launcher_hotkey_code"], saved["launcher_hotkey_name"]), (KEY_L, "j"))
        self.assertNotIn("launcher_hotkey_codes", saved, "a Nitro antiga não pode continuar abrindo o Launcher")
        self.assertEqual(km.global_hotkey_codes(saved), set(), "a tecla L sozinha não abre o Launcher")
        gui_support.pump_until(lambda: self.e.launcher_hotkey_button.get_label() == "CTRL + ALT + J", 150)
        self.assertEqual(self.e.launcher_hotkey_button.get_label(), "CTRL + ALT + J")

    def test_persiste_ao_reabrir_e_a_ajuda_mostra(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True, "alt": True})
        self.e.commit_remap_draft()
        self.e.win.destroy()
        reopened = cg.Editor()
        try:
            self.assertEqual(reopened.launcher_hotkey_combo, [CTRL, ALT, KEY_L])
            reopened.keyboard_mouse_active = True
            reopened.update_button_action_labels()
            self.assertEqual(reopened.launcher_hotkey_button.get_label(), "CTRL + ALT + J")
            help_dialog = reopened.build_help_dialog()
            texts = []

            def walk(widget):
                if isinstance(widget, Gtk.Label):
                    texts.append(widget.get_text())
                if isinstance(widget, Gtk.Container):
                    for child in widget.get_children():
                        walk(child)
            walk(help_dialog.get_content_area())
            help_dialog.destroy()
            self.assertIn("CTRL + ALT + J", texts)
        finally:
            reopened.win.destroy()
        self.e = cg.Editor()

    def test_restaurar_padroes_volta_a_nitro_sem_combinacao(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True})
        self.e._reset_remap_defaults()
        self.assertEqual(self.e.hotkey_draft, {"code": 148, "name": "", "combo": []})
        self.assertEqual(self.e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label(), "TECLA NITRO")
        self.e.commit_remap_draft()
        self.assertEqual(km.global_hotkey_codes(json.loads(CONFIG.read_text())), {148, 425})

    def test_voltar_de_combinacao_para_a_nitro_salva_e_reabilita_a_nitro(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True})
        self.e.commit_remap_draft()
        self.assertIsNone(self.e.apply_global_hotkey_capture("", 148))
        self.e.commit_remap_draft()
        saved = json.loads(CONFIG.read_text())
        self.assertEqual(saved["launcher_hotkey_combo"], [])
        self.assertIn(148, km.global_hotkey_codes(saved))

    def test_cancelar_nao_altera_o_salvo(self):
        self.dialog()
        self.e.apply_global_hotkey_capture("j", KEY_L, {"ctrl": True})
        self.assertEqual(self.e.launcher_hotkey_combo, [])
        self.assertEqual(json.loads(CONFIG.read_text()).get("launcher_hotkey_combo", []), [])


@unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
class RealKeys(Base):
    def test_ctrl_alt_l_de_verdade(self):
        self.dialog()
        xdotool_later(500, "ctrl+alt+j")
        self.e._begin_global_hotkey_capture()
        self.assertEqual(self.e.hotkey_draft, {"code": KEY_L, "name": "j", "combo": [CTRL, ALT, KEY_L]})

    def test_shift_super_f5_de_verdade(self):
        self.dialog()
        xdotool_later(500, "shift+super+F5")
        self.e._begin_global_hotkey_capture()
        self.assertEqual(self.e.hotkey_draft["combo"], [SHIFT, SUPER, 63])
        self.assertEqual(self.e.hotkey_draft["code"], 63)

    def test_so_a_modificadora_espera_a_tecla_principal(self):
        self.dialog()
        seen = {}

        def after_modifier():
            seen["message"] = [w.get_text() for w in self._labels(self.e.keyboard_capture_dialog)
                               if "pressione a outra tecla" in w.get_text()]
            seen["still_open"] = self.e.keyboard_capture_dialog is not None
            return False
        GLib.timeout_add(400, lambda: (subprocess.run(["xdotool", "keydown", "ctrl"]), False)[1])
        GLib.timeout_add(900, after_modifier)
        GLib.timeout_add(1100, lambda: (subprocess.run(["xdotool", "key", "k"]), False)[1])
        GLib.timeout_add(1300, lambda: (subprocess.run(["xdotool", "keyup", "ctrl"]), False)[1])
        self.e._begin_global_hotkey_capture()
        self.assertTrue(seen["still_open"], "apertar só a Ctrl não pode fechar a captura")
        self.assertTrue(seen["message"] and seen["message"][0].startswith("CTRL"), seen)
        self.assertEqual(self.e.hotkey_draft["combo"], [CTRL, 37])    # Ctrl+K (KEY_K = 37)

    @staticmethod
    def _labels(root):
        found = []

        def walk(widget):
            if isinstance(widget, Gtk.Label):
                found.append(widget)
            if isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    walk(child)
        if root is not None:
            walk(root)
        return found
