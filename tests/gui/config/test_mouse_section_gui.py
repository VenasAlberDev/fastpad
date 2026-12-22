"""Seção "Modo mouse" das configurações: combinação, velocidades e a função de cada botão."""
import json
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config  # noqa: E402
from devices.identity import ecodes  # noqa: E402
from input.mouse import DEFAULT_ACTIONS, Action, actions_from_json  # noqa: E402
from ui.config import devices_section, window as cg  # noqa: E402
from ui.config.app_shortcuts import MOUSE_COMBO  # noqa: E402
from ui.config.mouse_section import COMMAND_INDEX, KEYS_INDEX  # noqa: E402
from ui.gtk import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = HOME / ".config" / "fastpad" / "config.json"
A, B, X, Y, RB, HOME_BTN, SELECT, START = 304, 305, 307, 308, 311, 316, 314, 315
CTRL, C = 29, 46


class MouseSection(unittest.TestCase):
    def setUp(self):
        self.reopen(sample_config())

    def reopen(self, config=None):
        if config is not None:
            gui_support.write_config(HOME, config)
        self.e = editor = cg.Editor()
        self.addCleanup(lambda: editor.nav_stop.is_set() or editor.win.destroy())
        gui_support.wait_shown(self.e.win)

    @staticmethod
    def saved():
        return json.loads(CONFIG.read_text(encoding="utf-8"))

    def capture(self, *codes):
        """Segura e solta `codes`; devolve o aviso que ficou na captura, ou None se ela aceitou."""
        queue, seen = [(code, 1) for code in codes] + [(code, 0) for code in codes], []

        def step():
            if self.e.capture_dialog is None:
                return False
            if queue:
                code, value = queue.pop(0)
                self.e.handle_controller_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))
                return True
            seen.append(self.e.capture_progress.get_text())
            self.e.capture_dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(40, step)
        self.e._begin_button_capture(MOUSE_COMBO)
        return seen[0] if seen else None

    def test_combinacao_nova_e_gravada(self):
        self.assertEqual(self.e.mouse_combo_button.get_label(), "HOME + Y")
        self.assertIsNone(self.capture(HOME_BTN, RB))
        self.assertEqual(self.e.mouse_combo_button.get_label(), "HOME + RB")
        self.assertTrue(self.e.persist_changes())
        self.assertEqual(self.saved()["mouse_pad_combo"], [HOME_BTN, RB])

    def test_combinacao_sem_home_ou_que_se_confunde_e_recusada(self):
        self.assertIn("HOME", self.capture(RB, X))
        self.assertTrue(self.capture(HOME_BTN, SELECT), "é parte do atalho global")
        self.assertEqual(self.e.mouse_combo, [])
        config = sample_config()
        config["applications"][0]["shortcut_buttons"] = [HOME_BTN, X]
        self.e.win.destroy()
        self.reopen(config)
        self.assertIn(config["applications"][0]["name"], self.capture(HOME_BTN, X))

    def test_home_remapeado_vale_na_combinacao(self):
        self.e.button_mapping = {**self.e.button_mapping, "home": 704}
        self.assertIsNone(self.capture(704, X))
        self.assertEqual(self.e.mouse_combo, [HOME_BTN, X])

    def test_outros_atalhos_nao_tomam_a_combinacao(self):
        self.assertTrue(self.e.app_buttons_error([HOME_BTN, Y], []))
        self.assertIsNone(self.e.app_buttons_error([HOME_BTN, X], []))
        self.assertTrue(self.e.global_buttons_conflict(self.e.button_mapping, [HOME_BTN, Y]))

    def test_velocidades(self):
        for slider, direction in ((self.e.mouse_pointer_speed, "right"), (self.e.mouse_scroll_speed, "left")):
            self.e._focus(slider)
            for _ in range(2):
                self.e.navigate_focus(direction)
            self.assertIs(self.e.win.get_focus(), slider, "esquerda e direita mudam o valor, sem sair dele")
        self.e.persist_changes()
        self.assertEqual((self.saved()["mouse_pointer_speed"], self.saved()["mouse_scroll_speed"]), (150, 50))
        self.e.win.destroy()
        self.reopen({**sample_config(), "mouse_pointer_speed": 110})
        self.e.persist_changes()
        self.assertEqual(self.saved()["mouse_pointer_speed"], 110, "um valor fora dos passos não se perde")

    def test_funcoes_ficam_no_mapa_do_controle_em_uso(self):
        self.e.save_mouse_actions("pad", {A: Action("system", "maximize")})
        self.e.save_mouse_actions("", {B: Action("command", "~/x.sh")})
        data = self.saved()
        self.assertEqual(actions_from_json(data["mouse_profiles"]["pad"]), {A: Action("system", "maximize")})
        self.assertEqual(actions_from_json(data["mouse_actions"]), {B: Action("command", "~/x.sh")})
        self.e.persist_changes()
        self.assertEqual(self.saved()["mouse_profiles"], data["mouse_profiles"])
        self.e.device_fingerprint = "pad"
        dialog = self.e.build_mouse_buttons()
        self.addCleanup(dialog.destroy)
        self.assertEqual(dialog.actions, {A: Action("system", "maximize")})
        dialog.reset.clicked()
        self.assertEqual(dialog.actions, DEFAULT_ACTIONS)

    def choose(self, fill, code=A, answers=(Gtk.ResponseType.OK,)):
        """Abre a função de um botão, preenche com `fill(diálogo)` e responde; devolve o mapa que resultou."""
        parent = self.e.build_mouse_buttons()
        self.addCleanup(parent.destroy)
        queue = list(answers)

        def run(dialog):
            if len(queue) == len(answers):
                fill(dialog)
            return queue.pop(0)
        with mock.patch.object(cg.Gtk.Dialog, "run", run), \
                mock.patch("ui.config.mouse_section.MessageDialog") as message:
            self.e.choose_mouse_action(parent, code)
        self.warnings = message.call_count
        self.assertIsNone(self.e.mouse_keys_draft)
        return parent

    def test_escolher_comando_e_limpar_um_botao(self):
        def command(dialog):
            dialog.choice.choose(COMMAND_INDEX)
            self.assertTrue(dialog.command.get_mapped() and not dialog.keys_button.get_mapped())
            dialog.command.set_text(" ~/meu script.sh ")
        parent = self.choose(command)
        self.assertEqual(parent.actions[A], Action("command", "~/meu script.sh"))
        self.assertEqual(parent.rows[A].get_child().get_text(), "~/meu script.sh")
        self.assertNotIn(313, self.choose(lambda dialog: dialog.choice.choose(0), code=313).actions)

    def test_combinacao_de_teclas(self):
        def keys(dialog):
            dialog.choice.choose(KEYS_INDEX)
            self.assertTrue(self.e.apply_mouse_keys_capture([CTRL]), "modificadora sozinha não serve")
            self.assertIsNone(self.e.apply_mouse_keys_capture([C, CTRL]))
        self.assertEqual(self.choose(keys).actions[A], Action("keys", (CTRL, C)), "o Ctrl é apertado antes")

    def test_captura_das_teclas_chega_ao_botao(self):
        shown = []

        def keys(dialog):
            dialog.choice.choose(KEYS_INDEX)
            self.e.combo_capture = None
            message = Gtk.Label()
            for code in (CTRL, C):
                self.e._global_key_down(code, "", message)
            shown.append(dialog.keys_button.get_label())
        self.assertEqual(self.choose(keys).actions[A], Action("keys", (CTRL, C)))
        self.assertIn("CTRL", shown[0].upper())

    def test_sem_as_teclas_ou_o_comando_avisa_e_nao_fecha(self):
        for index in (KEYS_INDEX, COMMAND_INDEX):
            parent = self.choose(lambda dialog: dialog.choice.choose(index),
                                 answers=(Gtk.ResponseType.OK, Gtk.ResponseType.CANCEL))
            self.assertEqual(self.warnings, 1)
            self.assertNotIn(A, parent.actions)

    def test_controle_conectado_com_a_janela_aberta(self):
        """A lista de controles atualiza o "Configurar iniciador" aberto; os outros diálogos não têm essa parte."""
        dialog = self.e.build_mouse_buttons()
        self.addCleanup(dialog.destroy)
        self.e.active_app_dialog = dialog
        self.e.refresh_app_dialog_devices()
        self.e.active_app_dialog = None


if __name__ == "__main__":
    unittest.main()
