"""0.11.0: voltar para um app já aberto (log real: Heroic ok, Steam nunca era ativada).

Causa: a ativação procurava só pelo TÍTULO contendo o nome configurado. "Steam (Big Picture)" nunca
aparece num título (a janela se chama "Steam"), então caía em relançar `steam -bigpicture`, que não
traz a janela para a frente. Agora procura também pela classe da janela e pelos PIDs.
"""
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from system import processes, x11_windows  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()

WINDOW_SCRIPT = r'''
import sys, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
title, name, klass, width, height = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
window = Gtk.Window(title=title)
window.set_wmclass(name, klass)
window.set_default_size(width, height)
window.connect("destroy", Gtk.main_quit)
window.show_all()
Gtk.main()
'''

STEAM = {"name": "Steam (Big Picture)", "command": "steam", "arguments": "-bigpicture"}
HEROIC = {"name": "Heroic", "command": "/usr/bin/heroic", "arguments": "--console"}


def xdotool(*args):
    return subprocess.run(["xdotool", *args], capture_output=True, text=True).stdout.split()


class Names(unittest.TestCase):
    def test_variantes_do_titulo(self):
        self.assertEqual(x11_windows.app_window_name_variants(STEAM), ["Steam (Big Picture)", "Steam"])
        self.assertEqual(x11_windows.app_window_name_variants(HEROIC), ["Heroic"])

    def test_dicas_de_classe_vem_do_executavel(self):
        self.assertEqual(x11_windows.app_window_class_hints(STEAM), ["steam"])
        self.assertEqual(x11_windows.app_window_class_hints(HEROIC), ["heroic"])
        flat = {"name": "X", "command": "flatpak run com.heroicgameslauncher.hgl", "arguments": ""}
        self.assertEqual(x11_windows.app_window_class_hints(flat), ["hgl"])


class RealWindows(unittest.TestCase):
    """Janelas X11 reais no Xvfb: o localizador tem que achar a certa."""

    @classmethod
    def setUpClass(cls):
        cls.procs = []

        def spawn(title, name, klass, width, height):
            proc = subprocess.Popen([sys.executable, "-c", WINDOW_SCRIPT, title, name, klass, str(width), str(height)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            cls.procs.append(proc)
            return proc
        spawn("Steam", "steam", "Steam", 640, 480)                       # janela principal (título só "Steam")
        spawn("steam helper", "steam", "Steam", 80, 40)                  # auxiliar minúscula, mesma classe
        spawn("Heroic Games Launcher", "heroic", "Heroic", 700, 500)
        spawn("Outro programa", "outro", "Outro", 700, 500)
        import time
        for _ in range(100):
            if (xdotool("search", "--name", "^Heroic Games Launcher$") and xdotool("search", "--name", "^Steam$")
                    and xdotool("search", "--name", "^Outro programa$") and xdotool("search", "--name", "^steam helper$")):
                break
            time.sleep(0.1)
        time.sleep(0.3)
        cls.steam_id = xdotool("search", "--name", "^Steam$")[0]
        cls.helper_id = xdotool("search", "--name", "^steam helper$")[0]
        cls.heroic_id = xdotool("search", "--name", "^Heroic Games Launcher$")[0]
        cls.other_id = xdotool("search", "--name", "^Outro programa$")[0]

    @classmethod
    def tearDownClass(cls):
        for proc in cls.procs:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()

    def test_steam_e_achada_pela_classe_mesmo_com_titulo_diferente(self):
        found = x11_windows.find_app_window_ids(STEAM)
        self.assertEqual(found[:1], [self.steam_id])
        self.assertNotIn(self.heroic_id, found)
        self.assertNotIn(self.other_id, found)

    def test_janelinha_auxiliar_e_descartada(self):
        self.assertNotIn(self.helper_id, x11_windows.find_app_window_ids(STEAM))

    def test_heroic_e_achada(self):
        self.assertEqual(x11_windows.find_app_window_ids(HEROIC)[:1], [self.heroic_id])

    def test_app_sem_janela_nao_acha_nada(self):
        self.assertEqual(x11_windows.find_app_window_ids({"name": "Nada", "command": "inexistente-xyz", "arguments": ""}), [])

    def test_a_propria_janela_do_launcher_nunca_e_candidata(self):
        mine = {"name": "Outro programa", "command": "outro", "arguments": ""}
        self.assertEqual(x11_windows.find_app_window_ids(mine, own_pid=os.getpid())[:1], [self.other_id])   # outro processo
        self.assertEqual(x11_windows.find_app_window_ids(mine, pids=[self.procs[3].pid])[:1], [self.other_id])

    def test_busca_por_pid(self):
        by_pid = {"name": "sem-titulo-igual", "command": "nada-parecido", "arguments": ""}
        found = x11_windows.find_app_window_ids(by_pid, pids=[self.procs[2].pid])
        self.assertEqual(found[:1], [self.heroic_id])


class Activation(unittest.TestCase):
    """`activate_running_app` do Launcher usa a janela achada pela classe e não relança o comando."""

    def make_fake(self):
        calls = types.SimpleNamespace(closed=[], reactivated=[])
        fake = types.SimpleNamespace(
            close=lambda to="": calls.closed.append(to),
            leave_mouse_mode=lambda: None,
            in_background=lambda work, then: then(work()),
            app_request=None, mode="picker", closed=False, _focus_source=None,
        )
        fake.cancel_app_request = lambda **options: launcher_window.ControllerDialog.cancel_app_request(fake, **options)
        return fake, calls

    def test_steam_ativa_a_janela_da_classe_sem_relancar(self):
        fake, calls = self.make_fake()
        activated, launched = [], []
        patches = (
            (x11_windows, "activate_window_id_later", calls.reactivated.append),
            (processes, "application_process_pids", lambda app: [4242]),
            (x11_windows, "find_app_window_ids", lambda app, pids=(), own_pid=None: ["111", "222"]),
            (x11_windows, "activate_window_id", lambda window_id: activated.append(window_id) or True),
            (subprocess, "Popen", lambda *a, **k: launched.append(a)),
        )
        saved = [(obj, name, getattr(obj, name)) for obj, name, _ in patches]
        for obj, name, value in patches:
            setattr(obj, name, value)
        try:
            launcher_window.ControllerDialog.activate_running_app(fake, STEAM)
        finally:
            for obj, name, value in saved:
                setattr(obj, name, value)
        self.assertEqual(activated, ["111"])
        self.assertEqual(launched, [], "não deve relançar o comando quando achou a janela")
        self.assertEqual(calls.reactivated, ["111"])
        self.assertEqual(calls.closed, ["app"])

    def test_janela_que_recusa_tenta_a_proxima(self):
        fake, calls = self.make_fake()
        activated = []
        patches = (
            (x11_windows, "activate_window_id_later", calls.reactivated.append),
            (processes, "application_process_pids", lambda app: []),
            (x11_windows, "find_app_window_ids", lambda app, pids=(), own_pid=None: ["111", "222"]),
            (x11_windows, "activate_window_id", lambda window_id: activated.append(window_id) or window_id == "222"),
        )
        saved = [(obj, name, getattr(obj, name)) for obj, name, _ in patches]
        for obj, name, value in patches:
            setattr(obj, name, value)
        try:
            launcher_window.ControllerDialog.activate_running_app(fake, STEAM)
        finally:
            for obj, name, value in saved:
                setattr(obj, name, value)
        self.assertEqual(activated, ["111", "222"])
        self.assertEqual(calls.reactivated, ["222"])

    def test_reativacao_atrasada_e_um_processo_separado(self):
        started = []
        with mock.patch.object(x11_windows.shutil, "which", lambda name: f"/usr/bin/{name}"), \
                mock.patch.object(x11_windows.subprocess, "Popen", lambda *a, **k: started.append((a[0], k))):
            x11_windows.activate_window_id_later("0x42")
        (command, options), = started
        self.assertTrue(options["start_new_session"])
        self.assertIn("sleep 0.35", command[2])
        self.assertEqual(command[-3:], ["/usr/bin/xdotool", "windowactivate", "0x42"])
