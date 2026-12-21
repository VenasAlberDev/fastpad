"""B/Esc: 0.10.17 tinha duas etapas (desseleciona, depois sai). 0.10.21: o configurador e o Launcher SAEM DIRETO
(o B só volta uma tela quando há uma tela anterior: confirmação -> seletor, diálogos -> configurações)."""
import subprocess
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from system import instance  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()
from gi.repository import Gdk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""},
                     {"name": "Outro", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


class ConfigBack(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.editor = cg.Editor()
        gui_support.pump(500)
        self.launched = []
        self.original = subprocess.Popen
        subprocess.Popen = lambda cmd, *a, **k: self.launched.append(cmd) or types.SimpleNamespace(poll=lambda: None)

    def tearDown(self):
        subprocess.Popen = self.original
        self.editor.win.destroy()
        instance.release_config_window_lock()

    def back(self):
        self.editor.back_or_close()
        gui_support.pump(80)

    def has_selection(self):
        e = self.editor
        return (e.win.get_focus() is not None or e.view.get_selection().count_selected_rows() > 0
                or e.device_view.get_selection().count_selected_rows() > 0)

    def test_um_unico_b_salva_e_volta_ao_launcher_mesmo_com_selecao(self):
        self.assertTrue(self.has_selection(), "ao abrir, a tabela de aplicativos começa selecionada")
        self.back()
        self.assertEqual(len(self.launched), 1, "0.10.21: não existe mais a etapa de desselecionar")
        self.assertIn("--open-launcher", self.launched[0])

    def test_b_sai_direto_de_qualquer_foco(self):
        for widget in (self.editor.behavior_widgets[0], self.editor.device_view, self.editor.close_button):
            self.launched.clear()
            self.editor._focus(widget)
            gui_support.pump(80)
            self.back()
            self.assertEqual(len(self.launched), 1, widget)

    def test_b_com_o_menu_de_opcao_inicial_aberto_so_fecha_o_menu(self):
        e = self.editor
        e._focus(e.default_combo)
        e.default_combo.show_options()
        gui_support.pump(200)
        self.assertTrue(e.default_combo.is_popup_open())
        self.back()
        gui_support.pump_until(lambda: not e.default_combo.is_popup_open(), 1000)   # animação de saída do popover
        self.assertFalse(e.default_combo.is_popup_open())
        self.assertEqual(self.launched, [], "o menu é uma camada da tela: o 1º B só o fecha")
        self.back()
        self.assertEqual(len(self.launched), 1)

    def test_b_em_dialogo_volta_para_as_configuracoes_sem_sair(self):
        e = self.editor
        dialog = e.prepare_remap_dialog()
        responses = []
        dialog.connect("response", lambda _d, r: responses.append(r))
        try:
            self.back()
            self.assertEqual(responses, [cg.Gtk.ResponseType.CANCEL])
            self.assertEqual(self.launched, [])
        finally:
            dialog.destroy()
            e.active_remap_dialog = e.active_app_dialog = None

    def test_esc_do_teclado_segue_a_mesma_regra(self):
        event = types.SimpleNamespace(keyval=Gdk.KEY_Escape)
        self.editor.on_keyboard_key(None, event)
        gui_support.pump(80)
        self.assertEqual(len(self.launched), 1)


CONFIG = {**sample_config()}
CONFIG["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""},
                          {"name": "Dois", "command": "/bin/true", "arguments": ""}]


def key(keyval):
    return types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0))


def pad(code, value=1):
    return types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value)


class LauncherBack(unittest.TestCase):
    def setUp(self):
        self.d = launcher_window.ControllerDialog(None, dict(CONFIG), initial_input_mode="gamepad")
        self.d.show()
        gui_support.pump(300)
        self.d.window_has_focus = True

    def tearDown(self):
        if not self.d.closed:
            self.d.close()

    def selected_cards(self):
        return [i for i, b in enumerate(self.d.app_buttons) if b.get_style_context().has_class("selected")]

    def test_um_unico_b_fecha_o_launcher(self):
        self.assertEqual(self.selected_cards(), [0])
        self.d.process_event(pad(self.d.button_mapping["back"]))
        gui_support.pump_until(lambda: self.d.closed, 1500)
        self.assertTrue(self.d.closed, "0.10.21: sem a etapa de desselecionar")

    def test_esc_do_teclado_fecha_direto(self):
        self.d.on_key(None, key(Gdk.KEY_Escape))
        gui_support.pump_until(lambda: self.d.closed, 1500)
        self.assertTrue(self.d.closed)

    def test_b_na_confirmacao_volta_ao_seletor_sem_fechar(self):
        self.d.choose_app(0)
        gui_support.pump_until(lambda: self.d.mode == "confirm" and not self.d.view_transitioning, 2000)
        self.d.handle_back()
        gui_support.pump_until(lambda: self.d.mode == "picker" and not self.d.view_transitioning, 2000)
        gui_support.pump(150)
        self.assertEqual(self.d.mode, "picker")
        self.assertFalse(self.d.closed)
        self.assertEqual(self.selected_cards(), [0], "voltar da confirmação reapresenta o seletor selecionado")

    def test_b_com_o_foco_na_engrenagem_tambem_fecha_direto(self):
        self.d.focus_target = "settings"
        self.d.update_picker_selection(animate=False)
        self.d.handle_back()
        self.assertTrue(self.d.closed)

    def test_handle_back_nunca_repete_como_callback_de_idle(self):
        """Antes: idle_add(self.cancel) com cancel()==True repetia sem parar após fechar."""
        self.assertFalse(self.d.handle_back())      # fecha
        self.assertTrue(self.d.closed)
        self.assertFalse(self.d.handle_back())      # já fechado

    def test_clique_do_mouse_no_cartao_continua_funcionando(self):
        self.d.app_buttons[1].clicked()
        gui_support.pump_until(lambda: self.d.mode == "confirm", 2000)
        self.assertEqual(self.d.mode, "confirm")
        self.assertEqual(self.d.current_app["name"], "Dois")
