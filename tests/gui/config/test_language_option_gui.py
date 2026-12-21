"""Beta.15: o idioma nas configurações (seção Comportamento, na linha da pasta de logs).

Escolher outro idioma grava tudo e fecha a janela para o configurador reabri-la no novo idioma, de volta ao campo.
"""
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from devices.identity import ecodes  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from gi.repository import Gdk, Gtk  # noqa: E402  (depois das telas: elas fixam a versão 3.0)

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []


class LanguageOption(unittest.TestCase):
    def open(self, language="system", **kwargs):
        write_config(dict(sample_config(), language=language))
        editor = cg.Editor(**kwargs)
        self.addCleanup(lambda: editor.win.get_window() and editor.win.destroy())
        gui_support.wait_shown(editor.win)
        return editor

    def key(self, editor, keyval):
        editor.on_keyboard_key(None, types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0)))
        gui_support.pump(60)

    def button(self, editor, action):
        code = editor.button_mapping[action]
        for value in (1, 0):
            editor.handle_controller_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))
        gui_support.pump(60)

    def test_lista_os_idiomas_e_mostra_o_gravado(self):
        editor = self.open("en")
        self.assertEqual(editor.language_combo.items, ["Sistema", "Português", "English"])
        self.assertEqual(editor.language_combo.get_active(), 2)
        self.assertEqual(editor.collect_config()["language"], "en")

    def test_e_a_primeira_linha_de_comportamento_e_a_pasta_de_logs_a_ultima(self):
        """Pedido do teste da beta.15: o idioma numa linha própria, no topo; os logs sozinhos, no fim."""
        editor = self.open()
        combo, logs = editor.language_combo, editor.open_logs_button
        tops = [w.translate_coordinates(editor.win, 0, 0)[1] for w in (combo, *editor.behavior_widgets, logs)]
        self.assertEqual(tops, sorted(tops))
        self.assertEqual(len(set(tops)), len(tops), "cada item numa linha")

    def test_o_rotulo_fica_junto_da_lista(self):
        editor = self.open()
        combo = editor.language_combo
        label = next(child for child in combo.get_parent().get_children() if isinstance(child, Gtk.Label))
        label_x = label.translate_coordinates(editor.win, 0, 0)[0]
        combo_x = combo.translate_coordinates(editor.win, 0, 0)[0]
        self.assertEqual(label.get_text(), "Idioma")
        self.assertLess(combo_x - (label_x + label.get_allocated_width()), 30)

    def test_escolher_pelo_controle_grava_e_fecha_para_reabrir(self):
        editor = self.open("system")
        editor._focus(editor.language_combo)
        gui_support.pump(60)
        self.button(editor, "confirm")
        self.assertTrue(editor.language_combo.is_popup_open())
        self.button(editor, "dpad_down")
        self.button(editor, "dpad_down")
        self.button(editor, "confirm")
        self.assertTrue(gui_support.pump_until(lambda: editor.win.get_window() is None))
        self.assertTrue(editor.restart_for_language)
        self.assertEqual(STORE.load()["language"], "en")

    def test_escolher_pelo_teclado_grava_e_fecha_para_reabrir(self):
        editor = self.open("en")
        editor._focus(editor.language_combo)
        gui_support.pump(60)
        self.key(editor, Gdk.KEY_Return)
        self.key(editor, Gdk.KEY_Up)
        self.key(editor, Gdk.KEY_Return)
        self.assertTrue(gui_support.pump_until(lambda: editor.win.get_window() is None))
        self.assertTrue(editor.restart_for_language)
        self.assertEqual(STORE.load()["language"], "pt_BR")

    def test_escolher_o_mesmo_idioma_nao_fecha(self):
        editor = self.open("pt_BR")
        editor._focus(editor.language_combo)
        gui_support.pump(60)
        self.key(editor, Gdk.KEY_Return)
        self.key(editor, Gdk.KEY_Return)
        gui_support.pump(200)
        self.assertIsNotNone(editor.win.get_window())
        self.assertFalse(editor.restart_for_language)

    def test_trocar_o_idioma_grava_tambem_as_outras_mudancas(self):
        editor = self.open("system")
        editor.debug.set_active(not editor.debug.get_active())
        wanted = editor.debug.get_active()
        editor.language_combo.choose(2)
        self.assertEqual(STORE.load()["debug_logging"], wanted)
        self.assertEqual(STORE.load()["language"], "en")

    def test_sem_conseguir_gravar_a_lista_volta_e_a_janela_fica(self):
        editor = self.open("system")
        with mock.patch.object(editor, "_save", return_value=False):
            editor.language_combo.choose(2)
        gui_support.pump(100)
        self.assertEqual(editor.language_combo.get_active(), 0)
        self.assertFalse(editor.restart_for_language)
        self.assertIsNotNone(editor.win.get_window())
        self.assertEqual(STORE.load()["language"], "system")

    def test_reaberta_volta_ao_campo_de_idioma(self):
        editor = self.open("en", focus="language")
        self.assertTrue(gui_support.pump_until(lambda: editor.win.get_focus() is editor.language_combo))


if __name__ == "__main__":
    unittest.main()
