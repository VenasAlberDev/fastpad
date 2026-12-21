"""0.11.1: rolagem da página de configurações sem "pulo" ao passar pela tabela de controles conhecidos.

Os testes anteriores só olhavam o valor do Gtk.Adjustment. Este mede o que o usuário vê: a posição do
título "Controles conhecidos" na viewport tem que andar EXATAMENTE o que o scroll andou (qualquer diferença é
o conteúdo "pulando"), com ponteiro real (xdotool) sobre vários pontos e com eventos suaves de touchpad.
"""
import logging
import subprocess
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from gi.repository import Gdk, Gtk  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []


def config(devices=0):
    return {"config_version": 11, "any_controller": True, "debug_logging": False,
            "applications": [{"name": "Heroic", "command": "/bin/true", "arguments": ""},
                             {"name": "Steam", "command": "/bin/true", "arguments": ""}],
            "default_application": "Heroic", "button_mapping": {}, "button_mappings": {},
            "autolaunch_devices": [{"id": f"serial:{i}", "name": f"Controle {i}"} for i in range(devices)]}


class Base(unittest.TestCase):
    DEVICES = 0

    def setUp(self):
        (HOME / ".config" / "fastpad" / "known_devices.json").unlink(missing_ok=True)
        gui_support.write_config(HOME, config(self.DEVICES))
        self.e = cg.Editor()
        self.e.win.resize(1000, 760)
        self.e.win.move(0, 0)
        gui_support.wait_shown(self.e.win)
        subprocess.run(["xdotool", "search", "--name", "FastPad", "windowfocus"], capture_output=True)
        self.adj = self.e.settings_scroll.get_vadjustment()

    def tearDown(self):
        self.e.win.destroy()

    def title_y(self):
        return self.e.device_title.translate_coordinates(self.e.settings_scroll, 0, 0)[1]


class WheelDoesNotMoveContent(Base):
    def drift(self, records):
        bad = []
        for (v0, t0, u0), (v1, t1, u1) in zip(records, records[1:]):
            if abs(t1 - (t0 - (v1 - v0))) > 1.5 or u0 != u1:
                bad.append((v0, v1, t0, t1, u0, u1))
        return bad

    def scroll_with_pointer(self, x, y, clicks=36, button="5"):
        self.adj.set_value(0 if button == "5" else self.adj.get_upper())
        gui_support.pump(250)
        subprocess.run(["xdotool", "mousemove", str(x), str(y)])
        gui_support.pump(100)
        records = []
        for _ in range(clicks):
            subprocess.run(["xdotool", "click", button])
            gui_support.pump(70)
            records.append((self.adj.get_value(), self.title_y(), self.adj.get_upper()))
        return records

    def test_roda_real_sobre_varios_pontos_sem_deriva(self):
        for x, y in ((240, 170), (520, 330), (900, 480), (240, 480), (900, 170)):
            if True:
                records = self.scroll_with_pointer(x, y, clicks=26)
                self.assertEqual(self.drift(records), [], f"ponteiro em {x},{y}")

    def test_roda_para_cima_tambem(self):
        records = self.scroll_with_pointer(520, 330, button="4")
        self.assertEqual(self.drift(records), [])

    def test_touchpad_suave_com_ponteiro_sobre_a_tabela_e_sobre_a_pagina(self):
        pointer = Gdk.Display.get_default().get_default_seat().get_pointer()

        def smooth(window, dy):
            event = Gdk.Event.new(Gdk.EventType.SCROLL)
            event.window = window
            event.send_event = True
            event.time = Gdk.CURRENT_TIME
            event.x = event.x_root = 40.0
            event.y = event.y_root = 30.0
            event.direction = Gdk.ScrollDirection.SMOOTH
            event.delta_x, event.delta_y = 0.0, dy
            event.set_device(pointer)
            Gtk.main_do_event(event)
        for label, window in (("tabela", self.e.device_view.get_bin_window()), ("pagina", self.e.settings_scroll.get_window())):
            self.adj.set_value(0)
            gui_support.pump(250)
            records = []
            for _ in range(90):
                smooth(window, 0.2)
                gui_support.pump(25)
                records.append((self.adj.get_value(), self.title_y(), self.adj.get_upper()))
            self.assertEqual(self.drift(records), [], label)
            self.assertGreater(records[-1][0], records[0][0] + 100, f"{label}: tem que rolar a página")

    def test_nenhuma_anomalia_registrada_pelo_detector(self):
        with self.assertLogs("fastpad.config", level="WARNING") as captured:
            LOG = logging.getLogger("fastpad.config")
            LOG.warning("marcador")
            self.scroll_with_pointer(520, 330, clicks=20)
        self.assertEqual([m for m in captured.output if "SCROLL" in m], [])


class WheelWithKnownDevices(WheelDoesNotMoveContent):
    DEVICES = 3

    def test_com_controles_conhecidos_e_atualizacao_da_lista_durante_a_rolagem(self):
        self.adj.set_value(0)
        gui_support.pump(250)
        subprocess.run(["xdotool", "mousemove", "520", "330"])
        records = []
        for step in range(40):
            if step % 4 == 0:
                self.e.refresh_device_list()
            subprocess.run(["xdotool", "click", "5"])
            gui_support.pump(70)
            records.append((self.adj.get_value(), self.title_y(), self.adj.get_upper()))
        self.assertEqual(self.drift(records), [])


class InnerTable(Base):
    def rows(self, count):
        connected = [{"id": f"serial:{i}", "name": f"Controle {i}", "detail": str(i), "nodes": []} for i in range(count)]
        self.e._rebuild_device_table(connected)
        gui_support.pump(300)

    def test_tabela_que_cabe_nao_e_area_rolavel_aninhada(self):
        self.rows(2)
        scroller = self.e.device_view.get_parent()
        self.assertEqual(scroller.get_policy()[1], Gtk.PolicyType.NEVER)
        self.assertFalse(scroller.get_kinetic_scrolling())

    def test_tabela_grande_rola_por_dentro(self):
        self.rows(9)
        scroller = self.e.device_view.get_parent()
        self.assertEqual(scroller.get_policy()[1], Gtk.PolicyType.AUTOMATIC)
        self.assertTrue(scroller.get_kinetic_scrolling())
        self.rows(1)
        self.assertEqual(scroller.get_policy()[1], Gtk.PolicyType.NEVER)


class PageScroll(Base):
    """Vieram de test_01016_scroll_diagnostics.py, que saiu com o detector de saltos."""

    def test_animacao_de_foco_chega_ao_destino(self):
        self.e.animate_scroll_to(300.0)
        gui_support.pump(500)
        self.assertAlmostEqual(self.adj.get_value(), 300.0, delta=1.0)
        self.assertIsNone(self.e.scroll_animation_source)

    def test_roda_fora_das_tabelas_fica_com_o_gtk_e_interrompe_a_animacao(self):
        self.e.animate_scroll_to(300.0)
        self.assertFalse(self.e.on_settings_scroll(None, None), "quem rola a página é o GTK, com inércia")
        self.assertIsNone(self.e.scroll_animation_source)
        self.assertIsNone(self.e.scroll_animation_state)

    def test_analogico_direito_rola_a_pagina_e_para_no_centro(self):
        self.adj.set_value(0)
        self.e.set_right_scroll_axis(1.0)
        gui_support.pump(200)
        self.assertGreater(self.adj.get_value(), 20.0)
        self.e.set_right_scroll_axis(0.0)
        gui_support.pump(100)
        stopped = self.adj.get_value()
        gui_support.pump(100)
        self.assertEqual(self.adj.get_value(), stopped)
        self.assertIsNone(self.e.right_scroll_source)
