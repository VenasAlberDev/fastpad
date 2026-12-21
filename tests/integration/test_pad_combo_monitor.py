"""0.12.0: atalho global do controle com COMBINAÇÃO LIVRE de botões (`launcher_pad_combo`).

Vazio = o padrão HOME + SELECT + START (com os botões do perfil). Com a lista, só ela abre o Launcher."""
import json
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
_TMP = tempfile.TemporaryDirectory(prefix="pad-combo-test-")
os.environ["HOME"] = _TMP.name
os.environ.setdefault("XDG_RUNTIME_DIR", _TMP.name)

from input import gamepad as gi  # noqa: E402
import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config.store import STORE  # noqa: E402
from evdev import ecodes  # noqa: E402
from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()
A, B, LB, RB, SELECT, START, HOME = 304, 305, 310, 311, 314, 315, 316


class Pure(unittest.TestCase):
    def test_normalizacao(self):
        n = gi.normalize_pad_combo
        self.assertEqual(n([LB, RB]), [LB, RB])
        self.assertEqual(n(["310", 311.0, "x", -1, 99999, LB]), [LB, RB], "inválidos e repetidos saem")
        self.assertEqual(n([LB]), [], "um botão só não é combinação (perigoso: qualquer toque abriria)")
        self.assertEqual(n([]), [])
        self.assertEqual(n(None), [])
        self.assertEqual(n("310,311"), [])
        self.assertEqual(n([A, B, LB, RB]), [A, B, LB, RB])
        self.assertEqual(n([A, B, LB, RB, START]), [], "mais de 4 botões é impraticável")

    def test_pressionada_quando_todos_os_botoes_estao_segurados(self):
        p = gi.pad_combo_pressed
        self.assertTrue(p([LB, RB], {LB, RB}))
        self.assertTrue(p([LB, RB], {LB, RB, A}))
        self.assertFalse(p([LB, RB], {LB}))
        self.assertFalse(p([LB, RB], set()))
        self.assertFalse(p([], {LB, RB}), "combinação vazia nunca dispara")

    def test_home_aceita_os_apelidos_do_linux(self):
        # o botão HOME pode chegar como BTN_MODE (316) ou KEY_HOMEPAGE (172)
        self.assertTrue(gi.pad_combo_pressed([HOME, LB], {172, LB}, home_codes={316, 172}))
        self.assertFalse(gi.pad_combo_pressed([HOME, LB], {172, LB}))


class Config(unittest.TestCase):
    def test_padrao_vazio_e_normalizado_no_monitor(self):
        self.assertEqual(sample_config()["launcher_pad_combo"], [])
        write_config({**sample_config(), "launcher_pad_combo": ["310", 311, 311, "x"]})
        self.assertEqual(STORE.load()["launcher_pad_combo"], [LB, RB])
        write_config({**sample_config(), "launcher_pad_combo": [LB]})
        self.assertEqual(STORE.load()["launcher_pad_combo"], [])

    def test_configuracao_antiga_sem_a_chave_abre_com_o_padrao(self):
        data = sample_config()
        del data["launcher_pad_combo"]
        write_config(data)
        self.assertEqual(STORE.load()["launcher_pad_combo"], [])


class FakePad:
    def __init__(self):
        self.queue, (self.fd, self._w) = [], os.pipe()
        self.name = "pad-falso"
        self.held = set()

    def push(self, code, value):
        (self.held.add if value else self.held.discard)(code)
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


class MonitorLoop(unittest.TestCase):
    def run_pad(self, combo, script):
        write_config({**sample_config(), "launcher_pad_combo": combo})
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

    @staticmethod
    def press(pad, *codes, release=True):
        for code in codes:
            pad.push(code, 1)
            time.sleep(0.04)
        if release:
            for code in reversed(codes):
                pad.push(code, 0)
                time.sleep(0.03)

    def test_combinacao_livre_abre(self):
        self.assertEqual(len(self.run_pad([LB, RB], lambda pad: self.press(pad, LB, RB))), 1)

    def test_tres_botoes_na_ordem_que_for(self):
        self.assertEqual(len(self.run_pad([A, LB, RB], lambda pad: self.press(pad, RB, A, LB))), 1)

    def test_botao_sozinho_ou_incompleto_nao_abre(self):
        self.assertEqual(self.run_pad([LB, RB], lambda pad: self.press(pad, LB)), [])
        self.assertEqual(self.run_pad([A, LB, RB], lambda pad: self.press(pad, LB, RB)), [])

    def test_com_combinacao_livre_o_padrao_home_select_start_nao_abre_mais(self):
        self.assertEqual(self.run_pad([LB, RB], lambda pad: self.press(pad, START, SELECT, HOME)), [])

    def test_sem_combinacao_o_padrao_continua_abrindo(self):
        self.assertEqual(len(self.run_pad([], lambda pad: self.press(pad, START, SELECT, HOME))), 1)

    def test_botao_preso_nao_completa_a_combinacao(self):
        """A regra do 0.11.1 vale também aqui: o estado REAL do dispositivo manda."""
        def script(pad):
            pad.push(LB, 1)
            time.sleep(0.04)
            pad.held.discard(LB)                    # soltou sem o monitor ver
            pad.push(RB, 1)
            time.sleep(0.04)
            pad.push(RB, 0)
        self.assertEqual(self.run_pad([LB, RB], script), [])

    def test_repetir_segurando_nao_dispara_de_novo(self):
        def script(pad):
            self.press(pad, LB, RB, release=False)
            pad.push(A, 1); pad.push(A, 0); pad.push(A, 1)
            time.sleep(0.05)
            for code in (A, RB, LB):
                pad.push(code, 0)
        self.assertEqual(len(self.run_pad([LB, RB], script)), 1)


class DentroDoLauncher(unittest.TestCase):
    """Com combinação livre, os botões continuam valendo normalmente dentro do Launcher aberto."""

    def make(self, combo):
        return types.SimpleNamespace(
            config={"launcher_pad_combo": combo}, button_mapping=dict(DEFAULT_BUTTON_MAPPING),
            shortcut_pressed=set(), shortcut_pending_sources={}, shortcut_combo_active=False,
            _shortcut_home_codes=lambda: {316, 172}, _resolve_deferred_shortcut_button=lambda code: None)

    def test_padrao_reserva_start_select_home(self):
        dialog = self.make([])
        event = types.SimpleNamespace(code=HOME, value=1)
        self.assertTrue(launcher_window.ControllerDialog._consume_global_shortcut_keys(dialog, event))

    def test_combinacao_livre_nao_consome_nenhum_botao(self):
        dialog = self.make([A, LB])
        for code in (A, LB, HOME, START, SELECT):
            self.assertFalse(launcher_window.ControllerDialog._consume_global_shortcut_keys(
                dialog, types.SimpleNamespace(code=code, value=1)), code)
