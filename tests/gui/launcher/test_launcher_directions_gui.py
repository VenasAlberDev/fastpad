"""Beta.9: no Launcher, teclado, direcional e analógico seguem a mesma regra de direções."""
import types
import unittest
import unittest.mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from launcher.rules import navigation_step  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
from evdev import ecodes  # noqa: E402
from ui.gtk import Gdk  # noqa: E402

APPS = [{"name": name, "command": "/bin/true", "arguments": ""} for name in ("Um", "Dois", "Tres")]
KEYS = {"up": "Up", "down": "Down", "left": "Left", "right": "Right"}
HATS = {"up": (ecodes.ABS_HAT0Y, -1), "down": (ecodes.ABS_HAT0Y, 1),
        "left": (ecodes.ABS_HAT0X, -1), "right": (ecodes.ABS_HAT0X, 1)}


class Regra(unittest.TestCase):
    def test_passos(self):
        steps = lambda focus, mode="picker", **has: [navigation_step(mode, focus, way, **has) for way in KEYS]  # noqa: E731
        self.assertEqual(steps("apps"), ["bluetooth", 0, -1, 1])
        self.assertEqual(steps("bluetooth"), [0, "apps", "mouse", "settings"])
        self.assertEqual(steps("settings"), [0, "apps", "bluetooth", 0])
        self.assertEqual(steps("mouse"), [0, "apps", "power", "bluetooth"])
        self.assertEqual(steps("power"), [0, "apps", 0, "mouse"])
        self.assertEqual(steps("apps", mode="confirm"), [0, 0, -1, 1])
        self.assertEqual(steps("settings", mode="confirm"), [0, 0, -1, 1])
        self.assertTrue(all(steps("none")))

    def test_sem_conteudo_nem_categorias_baixo_nao_faz_nada(self):
        self.assertEqual(navigation_step("picker", "bluetooth", "down", content=False), 0)


class Tela(unittest.TestCase):
    def setUp(self):
        self.d = launcher_window.ControllerDialog(None, {**sample_config(), "applications": APPS}, autostart=False)
        self.addCleanup(lambda: self.d.closed or self.d.close())
        self.d.show()
        gui_support.pump(300)
        self.d.window_has_focus = True

    def key(self, way):
        self.d.on_key(None, types.SimpleNamespace(
            keyval=Gdk.keyval_from_name(KEYS[way]), state=Gdk.ModifierType(0)))

    def send(self, kind, code, value, wait, reset):
        if reset:
            self.d.last_axis_move = 0
        self.d.process_event(types.SimpleNamespace(type=kind, code=code, value=value, path=""))
        if wait:
            gui_support.pump(wait)

    def hat(self, way, wait=30, reset=True):
        self.send(ecodes.EV_ABS, *HATS[way], wait, reset)

    def button(self, way, wait=30, reset=True):
        code = self.d.button_mapping[f"dpad_{way}"]
        self.send(ecodes.EV_KEY, code, 1, wait, reset)
        self.send(ecodes.EV_KEY, code, 0, 0, False)

    def stick(self, way):
        code, value = HATS[way]
        axis = {ecodes.ABS_HAT0X: ecodes.ABS_X, ecodes.ABS_HAT0Y: ecodes.ABS_Y}[code]
        self.d.stick_up_at = float("-inf")      # outro empurrão, não a mesma diagonal
        self.d.handle_axis_transition(axis, value)
        gui_support.pump(30)

    def test_as_entradas_fazem_o_mesmo(self):
        for focus, selection in (("apps", 1), ("bluetooth", 1), ("settings", 0), ("none", 1)):
            for way in KEYS:
                results = []
                for send in (self.key, self.hat, self.button, self.stick):
                    self.d.focus_target, self.d.selection = focus, selection
                    self.d.update_picker_selection()
                    send(way)
                    results.append((self.d.focus_target, self.d.selection))
                self.assertEqual(len(set(results)), 1, f"{focus} {way}: {results}")

    def test_cima_leva_ao_bluetooth_ao_lado_da_engrenagem_e_baixo_volta_ao_mesmo_aplicativo(self):
        for send in (self.key, self.hat, self.button, self.stick):
            for selection in range(len(APPS)):
                self.d.focus_target, self.d.selection = "apps", selection
                for way, focus in (("down", "apps"), ("up", "bluetooth"), ("up", "bluetooth"), ("right", "settings"),
                                   ("right", "settings"), ("left", "bluetooth"), ("down", "apps")):
                    send(way)
                    self.assertEqual((self.d.focus_target, self.d.selection), (focus, selection), (send, way))

    def test_diagonal_no_direcional_leva_ao_bluetooth_sem_trocar_de_aplicativo(self):
        for events in (("right", "up"), ("up", "right")):
            for send in (self.hat, self.button):
                self.d.focus_target, self.d.selection, self.d.last_axis_move = "apps", 1, 0
                for way in events:
                    send(way, wait=0, reset=False)
                gui_support.pump(60)
                self.assertEqual((self.d.focus_target, self.d.selection), ("bluetooth", 1), (send, events))

    def test_passo_para_o_lado_que_nao_e_diagonal_fica(self):
        self.d.focus_target, self.d.selection = "apps", 0
        self.key("right")
        gui_support.pump(220)
        self.key("up")
        self.assertEqual((self.d.focus_target, self.d.selection), ("bluetooth", 1))
        self.key("down")
        self.key("left")
        self.key("up")
        self.assertEqual((self.d.focus_target, self.d.selection), ("bluetooth", 0), "esquerda nunca é desfeita")

    def lean(self, *steps):
        """Um eixo de cada vez, com a posição dos dois, como numa diagonal de verdade."""
        axes = {}
        reader = types.SimpleNamespace(axis_values=lambda: axes, active=False, grabbed=False,
                                       set_grabbed=lambda _on: False, stop=lambda: None)
        with unittest.mock.patch.object(self.d, "reader", reader):
            for code, x, y in steps:
                axes.update({ecodes.ABS_X: x, ecodes.ABS_Y: y})
                self.d.handle_axis_transition(code, 1 if {ecodes.ABS_X: x, ecodes.ABS_Y: y}[code] > 0 else -1)

    def test_diagonal_do_analogico_para_no_bluetooth_sem_ir_a_engrenagem(self):
        self.d.focus_target, self.d.selection = "apps", 1
        self.lean((ecodes.ABS_Y, 0.7, -0.8), (ecodes.ABS_X, 0.9, -0.8))
        self.assertEqual((self.d.focus_target, self.d.selection), ("bluetooth", 1))

    def test_nos_botoes_do_canto_o_analogico_inclinado_anda_so_para_o_lado(self):
        self.d.focus_target = "bluetooth"
        self.lean((ecodes.ABS_X, 0.9, 0.6), (ecodes.ABS_Y, 0.9, 0.6))
        self.assertEqual(self.d.focus_target, "settings")
