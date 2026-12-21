"""0.11.1: HOME sozinho (ex.: dentro do PCSX2) abria o Launcher.

Causa: o monitor guardava os botões "pressionados" por conta própria. Se START/SELECT eram soltos enquanto o
Launcher segurava o controle (EVIOCGRAB) — ou eventos se perdiam — o botão ficava "preso" e o HOME seguinte
completava a combinação. Agora o estado real do dispositivo (`active_keys`) descarta o que não está mais preso.
"""
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

import pytest

pytestmark = pytest.mark.slow   # laço real do monitor, com esperas

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_TMP = tempfile.TemporaryDirectory(prefix="pad-shortcut-test-")
os.environ["HOME"] = _TMP.name
os.environ.setdefault("XDG_RUNTIME_DIR", _TMP.name)

from launcher import rules  # noqa: E402
import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()
SELECT, START, HOME, A_BTN = 314, 315, 316, 304


class Pure(unittest.TestCase):
    def test_descarta_o_que_nao_esta_mais_pressionado(self):
        pressed = {SELECT, START, HOME}
        stale = rules.drop_stale_pressed(pressed, [HOME], HOME)
        self.assertEqual(stale, {SELECT, START})
        self.assertEqual(pressed, {HOME})

    def test_mantem_o_que_continua_pressionado_e_o_evento_em_curso(self):
        pressed = {SELECT, START}
        self.assertEqual(rules.drop_stale_pressed(pressed, [SELECT, START], START), set())
        pressed = {SELECT, HOME}
        self.assertEqual(rules.drop_stale_pressed(pressed, [], HOME), {SELECT})   # HOME é o evento atual
        self.assertEqual(pressed, {HOME})

    def test_estado_vazio_ou_nulo(self):
        pressed = {SELECT}
        self.assertEqual(rules.drop_stale_pressed(pressed, None, HOME), {SELECT})


class FakePad:
    """Controle falso: pipe de verdade (select funciona); `active_keys` é o estado REAL do dispositivo."""

    def __init__(self):
        self.queue, (self.fd, self._w) = [], os.pipe()
        self.name = "pad-falso"
        self.held = set()

    def push(self, code, value, really_held=None):
        """`really_held` define o estado real após o evento (None = acompanha o evento)."""
        if really_held is None:
            (self.held.add if value else self.held.discard)(code)
        else:
            self.held = set(really_held)
        self.queue.append(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))
        os.write(self._w, b"x")

    def read(self):
        os.read(self.fd, 4096)
        events, self.queue[:] = list(self.queue), []
        return events

    def active_keys(self):
        return list(self.held)

    def close(self):
        pass


class WatchLoop(unittest.TestCase):
    def run_pad(self, script):
        write_config(sample_config())
        pad = FakePad()
        opened = []
        original_device, original_idle = cl.evdev.InputDevice, cl.GLib.idle_add
        cl.evdev.InputDevice = lambda _node: pad
        cl.GLib.idle_add = lambda func, *args: opened.append(args)
        stop = threading.Event()
        launcher = object.__new__(launcher_monitor.ControllerLauncher)
        thread = threading.Thread(target=launcher.watch_controller,
                                  args=("/dev/null-fake", {}, "serial:FAKE", stop), daemon=True)
        try:
            thread.start()
            time.sleep(0.15)
            script(pad)
            time.sleep(0.4)
        finally:
            stop.set()
            thread.join(2)
            cl.evdev.InputDevice, cl.GLib.idle_add = original_device, original_idle
        return opened

    def tap(self, pad, code, really_held=None):
        pad.push(code, 1, really_held)
        time.sleep(0.04)
        pad.push(code, 0, really_held)
        time.sleep(0.04)

    def test_combinacao_completa_abre(self):
        def script(pad):
            pad.push(START, 1); time.sleep(0.04)
            pad.push(SELECT, 1); time.sleep(0.04)
            pad.push(HOME, 1); time.sleep(0.04)
            for code in (HOME, SELECT, START):
                pad.push(code, 0); time.sleep(0.03)
        self.assertEqual(len(self.run_pad(script)), 1)

    def test_home_sozinho_nao_abre(self):
        self.assertEqual(self.run_pad(lambda pad: self.tap(pad, HOME)), [])

    def test_home_depois_de_start_e_select_soltos_sem_o_monitor_ver_nao_abre(self):
        """O caso do PCSX2: START e SELECT foram soltos enquanto o Launcher segurava o controle."""
        def script(pad):
            pad.push(START, 1); time.sleep(0.04)
            pad.push(SELECT, 1); time.sleep(0.04)
            pad.held.clear()            # soltos de verdade, mas os eventos de soltura se perderam
            time.sleep(0.1)
            self.tap(pad, HOME)
        self.assertEqual(self.run_pad(script), [])

    def test_so_um_dos_dois_preso_tambem_nao_abre(self):
        def script(pad):
            pad.push(SELECT, 1); time.sleep(0.04)
            pad.held.clear()
            self.tap(pad, HOME)
        self.assertEqual(self.run_pad(script), [])

    def test_depois_de_preso_a_combinacao_real_ainda_abre(self):
        def script(pad):
            pad.push(START, 1); time.sleep(0.04)
            pad.held.clear()            # START ficou preso na lista do monitor
            time.sleep(0.1)
            pad.push(START, 1); time.sleep(0.04)
            pad.push(SELECT, 1); time.sleep(0.04)
            pad.push(HOME, 1); time.sleep(0.04)
        self.assertEqual(len(self.run_pad(script)), 1)

    def test_outro_botao_nao_atrapalha(self):
        def script(pad):
            pad.push(A_BTN, 1); time.sleep(0.04)
            pad.push(START, 1); time.sleep(0.04)
            pad.push(SELECT, 1); time.sleep(0.04)
            pad.push(HOME, 1); time.sleep(0.04)
        self.assertEqual(len(self.run_pad(script)), 1)
