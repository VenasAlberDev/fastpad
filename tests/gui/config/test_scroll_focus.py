"""0.10.17 item 1: navegação por foco rola de forma suave (sem salto do Viewport) e alcança as pontas.

Causa medida: o Gtk.Viewport tinha focus adjustment próprio e rolava instantaneamente até o widget
focado (ex.: 136 -> 372 px no mesmo frame); no último botão o valor parava abaixo do máximo.
"""
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import scrolling  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


class ScrollFocus(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.editor = cg.Editor()
        self.editor.win.resize(1100, 700)
        gui_support.wait_shown(self.editor.win)
        self.adj = self.editor.settings_scroll.get_vadjustment()

    def tearDown(self):
        self.editor.win.destroy()

    def maximum(self):
        return self.adj.get_upper() - self.adj.get_page_size()

    def settle(self, ms=500):
        gui_support.pump(ms)

    def test_viewport_nao_rola_sozinho_ao_receber_foco(self):
        viewport = self.editor.settings_scroll.get_child()
        self.assertIsNone(viewport.get_focus_vadjustment() and None)  # API existe
        far = self.editor.launcher_hotkey_button
        self.adj.set_value(0.0)
        self.editor.win.set_focus(None)
        far.grab_focus()
        # um ciclo curto do loop: o salto do GTK acontece aqui; a animação própria ainda não andou
        gui_support.pump(1)
        self.assertLess(self.adj.get_value(), 15.0, f"GTK rolou instantaneamente para {self.adj.get_value()}")

    def test_navegacao_para_baixo_sem_salto_instantaneo_nem_reversao(self):
        """A animação corre no relógio do teste: com a CPU ocupada, a pausa entre navegar e o primeiro ciclo do laço
        fazia o relógio real andar e o primeiro passo parecia um salto."""
        e = self.editor
        e._focus(e.view, select_tree=True, row_index=0)
        self.settle(400)
        clock = [0.0]
        patch = mock.patch.object(scrolling, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
        patch.start()
        self.addCleanup(patch.stop)
        worst_instant, reversals = 0.0, 0
        for _ in range(26):
            before = self.adj.get_value()
            e.navigate_focus("down")
            gui_support.pump(1)
            worst_instant = max(worst_instant, abs(self.adj.get_value() - before))
            values = []
            for _ in range(44):          # 0,35 s de animação em passos de 8 ms
                clock[0] += 0.008
                gui_support.pump(8)
                values.append(self.adj.get_value())
            self.assertTrue(gui_support.pump_until(lambda: e.scroll_animation_state is None))
            values.append(self.adj.get_value())
            steps = [b - a for a, b in zip([before] + values, values) if abs(b - a) > 0.01]
            reversals += sum(1 for a, b in zip(steps, steps[1:]) if a * b < 0)
        self.assertLess(worst_instant, 15.0, f"salto instantâneo de {worst_instant:.0f}px ao mudar o foco")
        self.assertEqual(reversals, 0, "o scroll reverteu a direção no meio de uma animação")

    def test_todo_widget_navegavel_fica_totalmente_visivel_ao_receber_foco(self):
        e = self.editor
        content = e.settings_scroll.get_child().get_child()
        widgets = [e.view, *e.action_buttons, e.default_combo, *e.behavior_widgets, e.open_logs_button, e.language_combo,
                   e.device_view, e.remove_device_button, *e.button_action_key_labels.values()]
        for widget in widgets:
            e._focus(widget)
            self.settle(450)
            x, y = widget.translate_coordinates(content, 0, 0)
            height = widget.get_allocated_height()
            top, bottom = self.adj.get_value(), self.adj.get_value() + self.adj.get_page_size()
            self.assertGreaterEqual(y, top - 1, f"{type(widget).__name__} cortado em cima")
            self.assertLessEqual(y + height, bottom + 1, f"{type(widget).__name__} cortado embaixo")

    def test_ultimo_botao_da_grade_leva_o_scroll_ao_fim(self):
        e = self.editor
        e._focus(e.launcher_hotkey_button)
        self.settle(600)
        self.assertAlmostEqual(self.adj.get_value(), self.maximum(), delta=1.5,
                               msg=f"faltam {self.maximum() - self.adj.get_value():.0f}px até o fim")

    def test_qualquer_botao_da_ultima_linha_leva_ao_fim(self):
        e = self.editor
        buttons = list(e.button_action_key_labels.values())
        columns = e.button_action_columns
        last_row = buttons[(len(buttons) - 1) // columns * columns:]
        for button in last_row:
            self.adj.set_value(0.0)
            e._focus(button)
            self.settle(600)
            self.assertAlmostEqual(self.adj.get_value(), self.maximum(), delta=1.5, msg=button.get_label())

    def test_voltar_ao_primeiro_item_leva_ao_topo(self):
        e = self.editor
        e._focus(e.launcher_hotkey_button)
        self.settle(500)
        e._focus(e.view, select_tree=True, row_index=0)
        self.settle(600)
        self.assertAlmostEqual(self.adj.get_value(), 0.0, delta=1.5)
