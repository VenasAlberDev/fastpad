"""0.10.17: a janela do Launcher não pode ficar sempre no topo quando está fora de foco."""
import subprocess
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()
from gi.repository import Gdk  # noqa: E402

CONFIG = dict(sample_config())
CONFIG["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""}]


class Recorder:
    """Registra as chamadas a set_keep_above da janela."""

    def __init__(self, window):
        self.calls = []
        self.original = window.set_keep_above
        window.set_keep_above = self.record

    def record(self, value):
        self.calls.append(bool(value))
        return self.original(value)


class LauncherStacking(unittest.TestCase):
    def setUp(self):
        self.d = launcher_window.ControllerDialog(None, dict(CONFIG))
        self.rec = Recorder(self.d.window)

    def tearDown(self):
        if not self.d.closed:
            self.d.close()

    def test_janela_nao_e_modal_nem_dialogo_preso(self):
        self.assertFalse(self.d.window.get_modal())
        self.assertEqual(self.d.window.get_type_hint(), Gdk.WindowTypeHint.NORMAL)

    def test_acima_das_outras_somente_com_foco(self):
        self.d.show()
        self.d.on_window_focus_in()
        self.assertEqual(self.rec.calls[-1], True)
        self.d.on_window_focus_out()
        self.assertEqual(self.rec.calls[-1], False, "fora de foco a janela não pode continuar em primeiro plano")

    def test_sem_foco_apos_abrir_ela_deixa_de_ficar_no_topo(self):
        # O gerenciador de janelas não entregou o foco (focus-stealing prevention): simulamos
        # is_active() == False; passado o prazo, a janela não pode continuar presa no topo.
        self.d.window.is_active = lambda: False
        self.d.show()
        gui_support.pump(2000)
        self.assertEqual(self.rec.calls[-1], False)

    def test_com_foco_apos_abrir_continua_no_topo(self):
        self.d.window.is_active = lambda: True
        self.d.show()
        gui_support.pump(2000)
        self.assertEqual(self.rec.calls[-1], True)

    def test_aparece_no_topo_ao_abrir(self):
        self.d.show()
        self.assertTrue(self.rec.calls and self.rec.calls[0] is True, "ao abrir deve vir à frente (hotkey durante um jogo)")

    def test_voltar_do_editor_de_iniciador_nao_prende_a_janela_no_topo(self):
        self.d.show()
        gui_support.pump(1800)
        self.rec.calls.clear()
        self.d.app_editor_process = types.SimpleNamespace(poll=lambda: 0, returncode=0)
        self.d.app_editor_active = True
        self.d.app_editor_name = "Um"
        original = STORE.load
        STORE.load = lambda: dict(CONFIG)
        try:
            self.d._poll_app_editor()
        finally:
            STORE.load = original
        gui_support.pump(300)
        self.assertNotIn(True, self.rec.calls)
        self.assertFalse(self.d.window.get_modal())
        self.assertEqual(self.d.window.get_type_hint(), Gdk.WindowTypeHint.NORMAL)

    def test_abrir_o_editor_nao_altera_o_tipo_da_janela(self):
        self.d.show()
        original = subprocess.Popen
        subprocess.Popen = lambda *a, **k: types.SimpleNamespace(poll=lambda: None)
        try:
            self.d.edit_selected_app()
        finally:
            subprocess.Popen = original
        self.assertFalse(self.d.window.get_modal())
        self.assertEqual(self.rec.calls[-1], False)
