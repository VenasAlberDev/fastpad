"""Beta.6: o que cada botão e cada tecla executa em cada tela do Launcher."""
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()
from gi.repository import Gdk  # noqa: E402

CONFIG = {**sample_config(), "confirm_before_launch": True}
CONFIG["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""},
                          {"name": "Dois", "command": "/bin/true", "arguments": ""}]
ACTIONS = ("activate_picker_selection", "launch", "back_to_picker", "handle_back", "toggle_confirm_checkbox",
           "edit_selected_app", "open_settings", "close_selected_app")

# (tela, seleção) -> função -> ação executada
EXPECTED = {
    ("picker", 1): {"confirm": "activate_picker_selection", "back": "handle_back", "select": "open_settings",
                    "edit": "edit_selected_app", "close": "close_selected_app"},
    ("confirm", 0): {"confirm": "launch", "back": "handle_back", "select": None, "edit": None,
                     "close": "toggle_confirm_checkbox"},
    ("confirm", 1): {"confirm": "back_to_picker", "back": "handle_back", "select": None, "edit": None,
                     "close": "toggle_confirm_checkbox"},
}


class Intents(unittest.TestCase):
    def setUp(self):
        self.d = launcher_window.ControllerDialog(None, dict(CONFIG))
        self.d.show()
        gui_support.pump(250)
        self.d.window_has_focus = True
        self.d.view_transitioning = False
        self.did = []
        for name in ACTIONS:
            setattr(self.d, name, lambda *_a, _n=name, **_k: self.did.append(_n))

    def tearDown(self):
        if not self.d.closed:
            self.d.close()

    def go_to(self, mode, selection):
        """Monta a tela de verdade: SIM, NÃO e a engrenagem só existem na tela deles."""
        if self.d.mode != mode:
            self.d.current_app = self.d.apps[0]
            {"picker": self.d.render_picker, "confirm": self.d.render_confirmation}[mode]()
            self.assertTrue(gui_support.pump_until(lambda: self.d.mode == mode and not self.d.view_transitioning))
        self.d.selection = selection

    def press(self, code):
        self.d.process_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=1))

    def cases(self):
        for (mode, selection), actions in EXPECTED.items():
            for function, action in actions.items():
                self.go_to(mode, selection)
                self.did.clear()
                with self.subTest(mode=mode, selection=selection, function=function):
                    yield function, [action] if action else []

    def test_botoes(self):
        # Combinação própria: START e SELECT não ficam reservados para o atalho padrão.
        self.d.config["launcher_pad_combo"] = [self.d.button_mapping["lb"], self.d.button_mapping["rb"]] \
            if "lb" in self.d.button_mapping else [310, 311]
        for function, expected in self.cases():
            self.press(self.d.button_mapping[function])
            self.assertEqual(self.did, [], "a ação sai pelo laço principal, não dentro do evento")
            gui_support.pump(30)
            self.assertEqual(self.did, expected)

    def test_start_confirma_com_atalho_global_proprio_sem_start(self):
        """Beta.7: com um atalho próprio sem START, ele não fazia nada no Launcher."""
        self.d.config["launcher_pad_combo"] = [310, 311]
        for mode, selection, expected in (("picker", 1, "activate_picker_selection"), ("confirm", 0, "launch"),
                                          ("confirm", 1, "back_to_picker")):
            self.go_to(mode, selection)
            self.did.clear()
            with self.subTest(mode=mode, selection=selection):
                self.press(self.d.button_mapping["start"])
                gui_support.pump(30)
                self.assertEqual(self.did, [expected])
                gui_support.pump(450)
                self.assertEqual(self.did, [expected], "não repete depois do adiamento")

    def test_a_acao_do_botao_e_decidida_quando_ele_e_apertado(self):
        self.go_to("confirm", 0)
        self.press(self.d.button_mapping["confirm"])
        self.d.selection = 1
        gui_support.pump(30)
        self.assertEqual(self.did, ["launch"])

    def test_teclas(self):
        names = {"select": "settings"}
        for function, expected in self.cases():
            keyval = Gdk.keyval_from_name(self.d.keyboard_mapping[names.get(function, function)])
            handled = self.d.on_key(None, types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0)))
            self.assertEqual(self.did, expected)
            self.assertEqual(handled, bool(expected))

    def test_espaco_e_enter_numerico_confirmam(self):
        for keyval in (Gdk.KEY_space, Gdk.KEY_KP_Enter):
            self.did.clear()
            self.assertTrue(self.d.on_key(None, types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0))))
            self.assertEqual(self.did, ["activate_picker_selection"])

    def test_start_e_select_adiados(self):
        start, select = self.d.button_mapping["start"], self.d.button_mapping["select"]
        for mode, selection, code, expected in (
                ("picker", 1, start, ["activate_picker_selection"]), ("confirm", 0, start, ["launch"]),
                ("confirm", 1, start, ["back_to_picker"]), ("picker", 1, select, ["open_settings"]),
                ("confirm", 0, select, [])):
            self.go_to(mode, selection)
            self.did.clear()
            with self.subTest(mode=mode, selection=selection, code=code):
                self.d._resolve_deferred_shortcut_button(code)
                self.assertEqual(self.did, expected)
