"""0.10.18: ao tomar o foco o Launcher CAPTURA teclado e controle; ao perder o foco, tudo é liberado.

Teclado: grab do Gdk.Seat (as teclas não vão para jogos/outros aplicativos). Controle: EVIOCGRAB exclusivo.
Nunca pode prender o usuário: a captura é liberada ao perder o foco, ao fechar, ao abrir o editor/configurações
e no Alt+Tab.
"""
import os
import subprocess
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()
from gi.repository import Gdk  # noqa: E402

CONFIG = dict(sample_config())
CONFIG["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""},
                          {"name": "Dois", "command": "/bin/true", "arguments": ""}]


class FakeSeat:
    def __init__(self, status=Gdk.GrabStatus.SUCCESS):
        self.status = status
        self.grabs = 0
        self.ungrabs = 0
        self.capabilities = []

    def grab(self, window, capabilities, owner_events, cursor, event, prepare_func, *data):
        self.grabs += 1
        self.capabilities.append(capabilities)
        return self.status

    def ungrab(self):
        self.ungrabs += 1


class FakeDevice:
    name, path = "Controle de teste", "/dev/input/event-teste"

    def __init__(self):
        self.grab_calls = 0
        self.ungrab_calls = 0
        self.fd, self._write = os.pipe()     # um controle parado: nada a ler

    def grab(self):
        self.grab_calls += 1

    def ungrab(self):
        self.ungrab_calls += 1

    def capabilities(self):
        return {}

    def absinfo(self, _code):
        raise OSError("sem eixos")

    def close(self):
        pass


def key(keyval, state=0):
    return types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(state))


class Capture(unittest.TestCase):
    def setUp(self):
        self.d = launcher_window.ControllerDialog(None, dict(CONFIG))
        self.seat = FakeSeat()
        self.d._keyboard_seat = lambda: self.seat
        self.pad = FakeDevice()
        self.d.device_path = "/dev/input/event-teste"
        with mock.patch("evdev.InputDevice", lambda _path: self.pad):
            self.d.show()
        gui_support.pump(300)

    def tearDown(self):
        if not self.d.closed:
            self.d.close()

    def reset_counts(self):
        self.seat.grabs = self.seat.ungrabs = 0
        self.pad.grab_calls = self.pad.ungrab_calls = 0
        self.d.keyboard_grabbed = False
        for reader in self.d.reader._readers.values():
            reader.grabbed = False

    def test_ao_receber_foco_captura_teclado_e_controle(self):
        self.reset_counts()
        self.d.on_window_focus_in()
        self.assertGreaterEqual(self.seat.grabs, 1, "teclado não capturado")
        self.assertTrue(self.d.keyboard_grabbed)
        self.assertEqual(self.pad.grab_calls, 1, "controle não capturado (EVIOCGRAB)")
        self.assertTrue(self.d.device_grabbed)

    def test_captura_so_do_teclado_no_seat(self):
        self.reset_counts()
        self.d.on_window_focus_in()
        self.assertEqual(self.seat.capabilities[-1], Gdk.SeatCapabilities.KEYBOARD,
                         "não capturar o mouse: só o teclado")

    def test_ao_perder_o_foco_libera_tudo(self):
        self.d.on_window_focus_in()
        self.d.on_window_focus_out()
        self.assertFalse(self.d.keyboard_grabbed)
        self.assertFalse(self.d.device_grabbed)
        self.assertGreaterEqual(self.seat.ungrabs, 1)
        self.assertGreaterEqual(self.pad.ungrab_calls, 1)

    def test_ao_fechar_libera_tudo(self):
        self.d.on_window_focus_in()
        self.d.close()
        self.assertFalse(self.d.keyboard_grabbed)
        self.assertGreaterEqual(self.seat.ungrabs, 1)
        self.assertGreaterEqual(self.pad.ungrab_calls, 1)

    def test_verificacao_de_foco_garante_a_captura_mesmo_sem_evento_focus_in(self):
        self.reset_counts()
        self.d.window.is_active = lambda: True
        self.d._focus_check(0)
        self.assertTrue(self.d.keyboard_grabbed)
        self.assertTrue(self.d.device_grabbed)

    def test_captura_e_idempotente(self):
        self.reset_counts()
        self.d.on_window_focus_in()
        self.d.on_window_focus_in()
        self.d._grab_inputs()
        self.assertEqual(self.seat.grabs, 1)
        self.assertEqual(self.pad.grab_calls, 1)

    def test_alt_tab_libera_o_teclado_para_o_usuario_nao_ficar_preso(self):
        self.d.on_window_focus_in()
        self.d.on_key(None, key(Gdk.KEY_Tab, Gdk.ModifierType.MOD1_MASK))
        self.assertFalse(self.d.keyboard_grabbed)
        self.assertGreaterEqual(self.seat.ungrabs, 1)

    def test_abrir_o_editor_libera_o_teclado(self):
        self.d.on_window_focus_in()
        original = subprocess.Popen
        subprocess.Popen = lambda *a, **k: types.SimpleNamespace(poll=lambda: None)
        try:
            self.d.edit_selected_app()
        finally:
            subprocess.Popen = original
        self.assertFalse(self.d.keyboard_grabbed, "o editor (outro processo) precisa do teclado")

    def test_falha_no_grab_do_teclado_nao_derruba_e_tenta_de_novo(self):
        self.reset_counts()
        self.seat.status = Gdk.GrabStatus.ALREADY_GRABBED
        self.d.on_window_focus_in()
        self.assertFalse(self.d.keyboard_grabbed)
        self.assertTrue(self.d.device_grabbed, "o controle é capturado mesmo se o teclado falhar")
        self.seat.status = Gdk.GrabStatus.SUCCESS
        self.d.window.is_active = lambda: True
        self.d._focus_check(0)
        self.assertTrue(self.d.keyboard_grabbed)

    def test_nao_captura_depois_de_fechado(self):
        self.d.close()
        self.reset_counts()
        self.d._grab_inputs()
        self.assertEqual(self.seat.grabs, 0)

    def test_esc_e_b_continuam_fechando_com_a_captura_ativa(self):
        self.d.on_window_focus_in()
        self.d.on_key(None, key(Gdk.KEY_Escape))     # 1º: desseleciona
        self.d.on_key(None, key(Gdk.KEY_Escape))     # 2º: sai
        self.assertTrue(self.d.closed)
        self.assertFalse(self.d.keyboard_grabbed)


class RealGrab(unittest.TestCase):
    """Grab REAL do servidor X de teste."""

    def test_grab_real_do_teclado_enquanto_focado_e_liberado_ao_fechar(self):
        d = launcher_window.ControllerDialog(None, dict(CONFIG))
        display = Gdk.Display.get_default()
        keyboard = display.get_default_seat().get_keyboard()
        try:
            d.show()
            gui_support.pump_until(lambda: d.keyboard_grabbed, 4000)
            self.assertTrue(d.keyboard_grabbed)
            self.assertTrue(display.device_is_grabbed(keyboard), "o servidor X não registra o grab do teclado")
        finally:
            d.close()
        gui_support.pump(200)
        self.assertFalse(display.device_is_grabbed(keyboard), "o grab do teclado vazou após fechar")
