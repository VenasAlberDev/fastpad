"""0.11.2: roda do mouse sobre as TABELAS (cabeçalho incluído) rola a página sem passar pela tabela aninhada."""
import subprocess
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from gi.repository import Gdk, Gtk  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
STEP = 73.2          # passo do GTK por "tique": page_size ** (2/3) com page=626


def config(devices):
    return {"config_version": 11, "any_controller": True, "debug_logging": False,
            "applications": [{"name": f"App {i}", "command": "/bin/true", "arguments": ""} for i in range(3)],
            "default_application": "App 0", "button_mapping": {}, "button_mappings": {},
            "autolaunch_devices": [{"id": f"serial:{i}", "name": f"Controle {i}"} for i in range(devices)]}


class Base(unittest.TestCase):
    DEVICES = 1

    def setUp(self):
        # o catálogo de controles conhecidos persiste no HOME de teste: sem limpar, os 9 controles de um teste
        # transbordam a tabela nos seguintes (e a tabela grande rola por dentro, de propósito)
        (HOME / ".config" / "fastpad" / "known_devices.json").unlink(missing_ok=True)
        gui_support.write_config(HOME, config(self.DEVICES))
        self.e = cg.Editor()
        self.e.win.resize(1000, 760)
        self.e.win.move(0, 0)
        gui_support.wait_shown(self.e.win)
        subprocess.run(["xdotool", "search", "--name", "FastPad", "windowfocus"], capture_output=True)
        self.adj = self.e.settings_scroll.get_vadjustment()
        self.pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
        self.reached = {"apps": 0, "devices": 0}
        self.e.view.scroller.connect("scroll-event", lambda *a: self.reached.__setitem__("apps", self.reached["apps"] + 1) or False)
        self.e.device_view.get_parent().connect(
            "scroll-event", lambda *a: self.reached.__setitem__("devices", self.reached["devices"] + 1) or False)

    def tearDown(self):
        self.e.win.destroy()

    def smooth(self, window, dy, x=20.0, y=10.0):
        event = Gdk.Event.new(Gdk.EventType.SCROLL)
        event.window = window
        event.send_event = True
        event.time = Gdk.CURRENT_TIME
        event.x = event.x_root = x
        event.y = event.y_root = y
        event.direction = Gdk.ScrollDirection.SMOOTH
        event.delta_x, event.delta_y = 0.0, dy
        event.set_device(self.pointer)
        Gtk.main_do_event(event)

    def tables(self):
        return {"apps": self.e.view, "devices": self.e.device_view}


class WheelOverTables(Base):
    def test_cabecalho_e_linhas_rolam_a_pagina_linearmente_sem_tocar_a_tabela(self):
        for name, view in self.tables().items():
            windows = {"cabecalho": view.get_column(1).get_button().get_window(),
                       "linhas": view.get_bin_window()}
            for label, window in windows.items():
                self.adj.set_value(250)
                gui_support.pump(1500)
                before = dict(self.reached)
                values = [self.adj.get_value()]
                for delta in (1.0, 0.5, 0.25, 1.0, 0.1):
                    self.smooth(window, delta)
                    gui_support.pump(60)
                    values.append(self.adj.get_value())
                steps = [round(b - a, 1) for a, b in zip(values, values[1:])]
                expected = [round(d * STEP, 1) for d in (1.0, 0.5, 0.25, 1.0, 0.1)]
                self.assertEqual(steps, expected, f"{name}/{label}")
                self.assertEqual(self.reached, before, f"{name}/{label}: o evento não pode passar pela tabela aninhada")

    def test_roda_do_mouse_com_ponteiro_parado_sobre_o_cabecalho_real(self):
        view = self.e.device_view
        # cabeçalho perto do pé da área que rola (626 px), com folga abaixo para os 5 passos; sem depender da altura das seções
        page_y = view.get_column(1).get_button().translate_coordinates(self.e.settings_scroll.get_child(), 0, 0)[1]
        self.adj.set_value(page_y - 560)
        gui_support.pump(1200)
        self.assertLessEqual(self.adj.get_value() + 5 * STEP, self.adj.get_upper() - self.adj.get_page_size())
        ox, oy = self.e.win.get_window().get_origin()[1:]
        header = view.get_column(1).get_button().translate_coordinates(self.e.win, 0, 0)
        subprocess.run(["xdotool", "mousemove", str(ox + header[0] + 150), str(oy + header[1] + 20)])
        gui_support.pump(300)
        values = [self.adj.get_value()]
        for _ in range(5):
            subprocess.run(["xdotool", "click", "5"])
            gui_support.pump(120)
            values.append(self.adj.get_value())
        steps = [round(b - a, 1) for a, b in zip(values, values[1:])]
        self.assertEqual(steps, [STEP] * 5)
        self.assertEqual(self.reached["devices"], 0)

    def test_subir_tambem(self):
        self.adj.set_value(600)
        gui_support.pump(1500)
        window = self.e.view.get_column(0).get_button().get_window()
        before = self.adj.get_value()
        self.smooth(window, -1.0)
        gui_support.pump(80)
        self.assertEqual(round(before - self.adj.get_value(), 1), STEP)

    def test_a_pagina_nunca_anda_em_dobro(self):
        window = self.e.device_view.get_column(1).get_button().get_window()
        self.adj.set_value(250)
        gui_support.pump(1500)
        before = self.adj.get_value()
        self.smooth(window, 1.0)
        gui_support.pump(150)
        self.assertEqual(round(self.adj.get_value() - before, 1), STEP)

    def test_roda_fora_das_tabelas_continua_igual(self):
        window = self.e.settings_scroll.get_window()
        self.adj.set_value(250)
        gui_support.pump(1500)
        before = self.adj.get_value()
        self.smooth(window, 1.0)
        gui_support.pump(80)
        self.assertEqual(round(self.adj.get_value() - before, 1), STEP)


class BigTable(Base):
    DEVICES = 9

    def test_tabela_com_muitas_linhas_rola_por_dentro(self):
        gui_support.pump(500)
        scroller = self.e.device_view.get_parent()
        inner = scroller.get_vadjustment()
        self.assertGreater(inner.get_upper(), inner.get_page_size() + 1, "pré-condição: tabela transborda")
        self.adj.set_value(250)
        gui_support.pump(1500)
        page_before, inner_before = self.adj.get_value(), inner.get_value()
        self.smooth(self.e.device_view.get_bin_window(), 0.5, y=30.0)
        gui_support.pump(150)
        self.assertGreater(inner.get_value(), inner_before, "a tabela grande rola por dentro")
        self.assertEqual(self.adj.get_value(), page_before, "e a página não anda junto")
