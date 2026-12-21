"""0.11.1: fechar um app também fecha o que ele abriu (ex.: PCSX2 aberto pelo Heroic), com opção para desligar.

Árvore real observada no sistema do usuário (ps durante o jogo):
  heroic (líder da sessão) > pcsx2.sh > bwrap > bwrap > pcsx2-qt         (mesma sessão)
  bwrap xdg-dbus-proxy (pai = systemd --user, MAS na mesma sessão)
Aqui reproduzimos esse formato com processos de verdade (inclusive "órfão" e um que ignora SIGTERM).
"""
import os
import random
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

import gui_support

HOME = gui_support.bootstrap()

from system import processes  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()

PARENT = r'''
import os, signal, subprocess, sys, time
out = sys.argv[1]
REAL = os.path.realpath(sys.executable)      # filhos NÃO podem parecer o app (o app é o link com outro nome)
def spawn(code):
    return subprocess.Popen([REAL, "-c", code])
SLEEPER = "import time; time.sleep(120)"
STUBBORN = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(120)"
CHAIN = "import subprocess,time; subprocess.Popen([%r,'-c','import time; time.sleep(120)']); time.sleep(120)" % REAL
pids = {}
pids["child"] = spawn(SLEEPER).pid
pids["stubborn"] = spawn(STUBBORN).pid
pids["chain"] = spawn(CHAIN).pid
# "órfão": duplo fork, o pai intermediário morre e o processo vira filho do init/subreaper
r, w = os.pipe()
if os.fork() == 0:
    if os.fork() == 0:
        os.write(w, str(os.getpid()).encode()); os.close(w)
        os.execv(REAL, [REAL, "-c", "import time; time.sleep(120)"])
    os._exit(0)
os.close(w)
os.waitpid(-1, os.WNOHANG)
pids["orphan"] = int(os.read(r, 32))
time.sleep(0.3)
import json
open(out, "w").write(json.dumps(pids))
time.sleep(120)
'''


def alive(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[-1].split()[0]
    except OSError:
        return False
    return state not in ("Z", "X")


class Tree:
    """Sobe o "app" falso numa sessão própria (como o Launcher faz) e um processo alheio em outra."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="close-children-")
        self.name = f"fkapp{random.randint(1000, 9999)}"
        self.link = Path(self.dir) / self.name
        self.link.symlink_to(sys.executable)
        out = Path(self.dir) / "pids.json"
        self.proc = subprocess.Popen([str(self.link), "-c", PARENT, str(out)], start_new_session=True)
        for _ in range(100):
            if out.exists() and out.read_text().strip().endswith("}"):
                break
            time.sleep(0.1)
        import json
        self.pids = json.loads(out.read_text())
        self.pids["parent"] = self.proc.pid
        self.stranger = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], start_new_session=True)
        self.app = {"name": "App falso", "command": str(self.link), "arguments": ""}

    def cleanup(self):
        for pid in [*self.pids.values(), self.stranger.pid]:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        for proc in (self.proc, self.stranger):
            try:
                proc.wait(timeout=2)
            except Exception:
                pass


class Closing(unittest.TestCase):
    def setUp(self):
        self.tree = Tree()

    def tearDown(self):
        self.tree.cleanup()

    def test_a_arvore_do_teste_esta_montada(self):
        for name, pid in self.tree.pids.items():
            self.assertTrue(alive(pid), name)
        self.assertEqual(os.getsid(self.tree.pids["child"]), self.tree.pids["parent"])

    def test_familia_inclui_filhos_netos_e_orfaos_da_mesma_sessao(self):
        family = processes.application_family([self.tree.pids["parent"]])
        for name in ("child", "stubborn", "chain", "orphan"):
            self.assertIn(self.tree.pids[name], family, name)
        self.assertNotIn(self.tree.stranger.pid, family)
        self.assertNotIn(os.getpid(), family)

    def test_fechar_leva_o_app_e_tudo_o_que_ele_abriu(self):
        processes.close_application_processes(self.tree.app, kill_children=True, grace=0.6)
        time.sleep(0.4)
        try:
            self.tree.proc.wait(timeout=2)
        except Exception:
            pass
        for name, pid in self.tree.pids.items():
            self.assertFalse(alive(pid), f"{name} ({pid}) ainda vivo")
        self.assertTrue(alive(self.tree.stranger.pid), "processo alheio não pode ser fechado")

    def test_quem_ignora_sigterm_leva_sigkill(self):
        self.assertTrue(alive(self.tree.pids["stubborn"]))
        started = time.monotonic()
        processes.close_application_processes(self.tree.app, kill_children=True, grace=0.5)
        self.assertLess(time.monotonic() - started, 3.0)
        time.sleep(0.3)
        self.assertFalse(alive(self.tree.pids["stubborn"]))

    def test_sem_a_opcao_so_o_app_fecha(self):
        processes.close_application_processes(self.tree.app, kill_children=False)
        time.sleep(0.4)
        try:
            self.tree.proc.wait(timeout=2)
        except Exception:
            pass
        self.assertFalse(alive(self.tree.pids["parent"]))
        for name in ("child", "stubborn", "chain", "orphan"):
            self.assertTrue(alive(self.tree.pids[name]), f"{name} não devia ter sido fechado")

    def test_o_proprio_launcher_e_ancestrais_sao_protegidos(self):
        protected = processes.protected_process_ids()
        self.assertIn(os.getpid(), protected)
        self.assertIn(os.getppid(), protected)
        fake_table = {10: (1, 10, 5), 11: (10, 10, 6), os.getpid(): (11, 10, 7)}
        family = processes.application_family([10], fake_table)
        self.assertNotIn(os.getpid(), family, "o Launcher dentro da árvore não pode ser morto")
        self.assertIn(11, family) if 11 not in processes.protected_process_ids(fake_table) else None

    def test_app_nao_encontrado_nao_faz_nada(self):
        missing = {"name": "Nada", "command": "inexistente-zzz", "arguments": ""}
        self.assertFalse(processes.close_application_processes(missing, kill_children=True))
        self.assertTrue(alive(self.tree.stranger.pid))

    def test_nome_de_cgroup_dedicado(self):
        self.assertEqual(processes._cgroup_scope(os.getpid()) == "" or processes._cgroup_scope(os.getpid()).startswith("app-"), True)


class Option(unittest.TestCase):
    def test_padrao_ligado_e_normalizado(self):
        self.assertTrue(sample_config()["kill_child_processes"])
        write_config({**sample_config(), "kill_child_processes": False})
        self.assertFalse(STORE.load()["kill_child_processes"])
        write_config({k: v for k, v in sample_config().items() if k != "kill_child_processes"})
        self.assertTrue(STORE.load()["kill_child_processes"], "configuração antiga: ligado")

    def test_x_no_launcher_respeita_a_opcao(self):
        for flag in (True, False):
            config = {**sample_config(), "kill_child_processes": flag}
            config["applications"] = [{"name": "Um", "command": "/bin/true", "arguments": ""}]
            dialog = launcher_window.ControllerDialog(None, config, initial_input_mode="keyboard")
            dialog.show()
            gui_support.pump(250)
            calls = []
            saved = (processes.is_application_running, processes.close_application_processes)
            processes.is_application_running = lambda app: False
            processes.close_application_processes = lambda app, kill_children=True, grace=2.0: calls.append(kill_children) or True
            try:
                dialog.apply_running_app_states({0})
                dialog.selection = 0
                dialog.close_selected_app()
                gui_support.pump_until(lambda: bool(calls), 3000)
            finally:
                processes.is_application_running, processes.close_application_processes = saved
                dialog.close()
            self.assertEqual(calls, [flag])


class SettingsUi(unittest.TestCase):
    def test_caixa_na_tela_de_configuracoes_e_gravada(self):
        from ui.config import window as cg  # noqa: E402
        from ui.config import devices_section  # noqa: E402
        cg.find_gamepad = lambda path=None: None
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, {"config_version": 11, "any_controller": True, "debug_logging": False,
            "applications": [{"name": "A", "command": "/bin/true", "arguments": ""}], "default_application": "A",
            "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {}})
        editor = cg.Editor()
        try:
            gui_support.pump(400)
            self.assertEqual(editor.kill_children.get_label(), "Ao fechar um app, fechar também os processos abertos por ele")
            self.assertTrue(editor.kill_children.get_active(), "ligado por padrão")
            self.assertIn(editor.kill_children, editor.behavior_widgets, "navegável pelo controle")
            editor.kill_children.set_active(False)
            self.assertFalse(editor.collect_config()["kill_child_processes"])
            editor.kill_children.set_active(True)
            self.assertTrue(editor.collect_config()["kill_child_processes"])
        finally:
            editor.win.destroy()
