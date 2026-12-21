"""0.10.18: o Launcher PRECISA tomar o foco ao aparecer (e receber os inputs), sem ficar preso no topo.

No X11 o gerenciador de janelas pode negar o foco (focus-stealing prevention) quando o pedido não traz um
horário de usuário válido. O Launcher pede foco com o horário do servidor X, VERIFICA e repete; se ainda
assim não ficar ativo, usa a ativação externa (xdotool/wmctrl).
"""
import shutil
import subprocess
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()
from gi.repository import Gdk, Gtk  # noqa: E402

CONFIG = dict(sample_config())
CONFIG["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""}]


def focused_xid():
    out = subprocess.run(["xdotool", "getwindowfocus"], capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else None


def xid_of(window):
    from gi.repository import GdkX11
    return GdkX11.X11Window.get_xid(window.get_window())


class FocusOnShow(unittest.TestCase):
    def setUp(self):
        self.d = launcher_window.ControllerDialog(None, dict(CONFIG))

    def tearDown(self):
        if not self.d.closed:
            self.d.close()

    def test_pede_foco_com_horario_do_servidor_x_e_nao_com_tempo_zero(self):
        calls = []
        original = self.d.window.present_with_time
        self.d.window.present_with_time = lambda stamp: (calls.append(stamp), original(stamp))[1]
        self.d.show()
        self.assertTrue(calls, "show() deve usar present_with_time")
        self.assertNotEqual(calls[0], 0, "timestamp 0 (CURRENT_TIME) é ignorado pela prevenção de roubo de foco")
        self.assertNotEqual(calls[0], Gdk.CURRENT_TIME)

    def test_verifica_e_repete_ate_ficar_ativo(self):
        attempts = []
        self.d.window.present_with_time = lambda stamp: attempts.append(stamp)
        state = {"checks": 0}

        def is_active():
            state["checks"] += 1
            return state["checks"] > 3
        self.d.window.is_active = is_active
        self.d.show()
        gui_support.pump_until(lambda: self.d._focus_source is None, 2500)   # acabaram as verificações
        self.assertGreaterEqual(len(attempts), 2, "deve insistir enquanto não estiver ativo")
        self.assertTrue(self.d.focus_acquired)
        count = len(attempts)
        gui_support.pump(1500)
        self.assertEqual(len(attempts), count, "depois de ativo não insiste mais")

    def test_ativacao_externa_quando_o_gerenciador_ignora_o_pedido(self):
        commands = []
        original_run = subprocess.run
        subprocess.run = lambda cmd, *a, **k: commands.append(cmd) or types.SimpleNamespace(returncode=0)
        try:
            self.d.window.is_active = lambda: False
            self.d.window.present_with_time = lambda stamp: None
            self.d.show()
            gui_support.pump_until(lambda: any(str(c[0]).endswith(("xdotool", "wmctrl")) for c in commands), 3500)
        finally:
            subprocess.run = original_run
        self.assertTrue(any(c[0] in ("xdotool", "wmctrl") or str(c[0]).endswith(("xdotool", "wmctrl")) for c in commands),
                        f"nenhuma ativação externa tentada: {commands}")

    def test_tentativas_sao_limitadas(self):
        attempts = []
        self.d.window.is_active = lambda: False
        self.d.window.present_with_time = lambda stamp: attempts.append(stamp)
        original_run = subprocess.run
        subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0)
        try:
            self.d.show()
            gui_support.pump_until(lambda: self.d._focus_source is None, 4500)   # acabaram as verificações
            count = len(attempts)
            gui_support.pump(2000)
        finally:
            subprocess.run = original_run
        self.assertEqual(len(attempts), count, "não pode insistir para sempre")
        self.assertLessEqual(count, 12)

    def test_sem_foco_ele_deixa_de_ficar_no_topo_depois_das_tentativas(self):
        calls = []
        original = self.d.window.set_keep_above
        self.d.window.set_keep_above = lambda v: (calls.append(bool(v)), original(v))[1]
        self.d.window.is_active = lambda: False
        self.d.window.present_with_time = lambda stamp: None
        original_run = subprocess.run
        subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0)
        try:
            self.d.show()
            gui_support.pump_until(lambda: calls and calls[-1] is False, 4500)
        finally:
            subprocess.run = original_run
        self.assertEqual(calls[-1], False)

    def test_fechar_cancela_as_tentativas_pendentes(self):
        attempts = []
        self.d.window.is_active = lambda: False
        self.d.window.present_with_time = lambda stamp: attempts.append(stamp)
        self.d.show()
        self.d.close()
        count = len(attempts)
        gui_support.pump(2500)
        self.assertEqual(len(attempts), count)


@unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
class RealX11Focus(unittest.TestCase):
    """Foco REAL no servidor X de teste: outra janela está focada e o Launcher precisa tomá-lo."""

    def test_launcher_toma_o_foco_de_outra_janela(self):
        other = Gtk.Window(title="outra-janela")
        other.show_all()
        other.present()
        gui_support.pump(500)
        d = launcher_window.ControllerDialog(None, dict(CONFIG))
        try:
            d.show()
            gui_support.pump_until(lambda: focused_xid() == xid_of(d.window), 4000)
            self.assertEqual(focused_xid(), xid_of(d.window), "o Launcher não recebeu o foco de entrada")
            self.assertTrue(d.focus_acquired or d.window.is_active())
        finally:
            d.close()
            other.destroy()

    def test_teclas_chegam_ao_launcher_depois_de_abrir(self):
        other = Gtk.Window(title="outra-janela-2")
        other.show_all()
        other.present()
        gui_support.pump(400)
        d = launcher_window.ControllerDialog(None, dict(CONFIG))
        d.apps = [{"name": "Um", "command": "/bin/true", "arguments": ""}, {"name": "Dois", "command": "/bin/true", "arguments": ""}]
        try:
            d.show()
            gui_support.pump_until(lambda: focused_xid() == xid_of(d.window), 4000)
            subprocess.run(["xdotool", "key", "Right"], check=True)
            gui_support.pump(500)
            self.assertEqual(d.selection, 1, "a tecla enviada ao sistema não chegou ao Launcher")
        finally:
            d.close()
            other.destroy()
