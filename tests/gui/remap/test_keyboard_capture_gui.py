"""0.12.0 (GUI): atalho global por teclado com duas teclas comuns, segurar/soltar e recusa dos atalhos do sistema."""
import json
import os
import threading
import time
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()
os.environ["XDG_CURRENT_DESKTOP"] = "X-Cinnamon"
os.environ["FASTPAD_NO_GSETTINGS"] = "1"      # nunca consultar o gsettings real nos testes

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from devices import key_reader as key_capture  # noqa: E402
from input import keyboard as km  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = HOME / ".config" / "fastpad" / "config.json"
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
CTRL, ALT, KEY_L, KEY_T, TAB, F1, F2, F5, F12 = 29, 56, 38, 20, 15, 59, 60, 63, 88
REAL_KEY_CAPTURE = key_capture.KeyCapture


class FakeDevice:
    def __init__(self, keys):
        self.keys, self.name, self.queue = keys, "teclado-falso", []
        self.fd, self._w = os.pipe()

    def capabilities(self):
        return {key_capture.EV_KEY: list(self.keys)}

    def push(self, code, value=1):
        self.queue.append(types.SimpleNamespace(type=key_capture.EV_KEY, code=code, value=value))
        os.write(self._w, b"x")

    def read(self):
        os.read(self.fd, 4096)
        events, self.queue[:] = list(self.queue), []
        return events

    def close(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.wait_shown(self.e.win)
        self.dialog = self.e.build_remap_dialog("keyboard")
        self.dialog.show_all()
        gui_support.pump(300)
        self.keyboard = FakeDevice([30, KEY_L, KEY_T, TAB, CTRL, ALT, F1, F2, F5, F12])
        key_capture.KeyCapture = lambda callback: REAL_KEY_CAPTURE(
            callback, list_devices=lambda: ["/dev/fake"], open_device=lambda _p: self.keyboard)

    def tearDown(self):
        key_capture.KeyCapture = REAL_KEY_CAPTURE
        self.dialog.destroy()
        self.e.win.destroy()

    def capture(self, *events, spacing=0.1, start=0.5, tail=0.0):
        """Abre a captura e injeta (código, valor) no teclado falso; `tail` = espera extra antes do fim."""
        seen = {}

        def feed():
            time.sleep(start)
            for code, value in events:
                self.keyboard.push(code, value)
                time.sleep(spacing)
            time.sleep(tail)

        def snapshot():
            message = self.e.keyboard_capture_message
            seen["message"] = message.get_text() if message is not None else None
            seen["open"] = self.e.keyboard_capture_dialog is not None
            return False
        threading.Thread(target=feed, daemon=True).start()
        GLib.timeout_add(int((start + spacing * (len(events) + 1)) * 1000) + 150, snapshot)
        GLib.timeout_add(int((start + spacing * (len(events) + 2) + tail) * 1000) + 2500, self._give_up)
        self.e._begin_global_hotkey_capture()
        return seen

    def _give_up(self):
        dialog = getattr(self.e, "keyboard_capture_dialog", None)
        if dialog is not None:
            dialog.response(Gtk.ResponseType.CANCEL)
        return False

    def label(self):
        return self.e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label()


class DuasTeclasComuns(Base):
    def test_f1_mais_f2_juntas_viram_a_combinacao(self):
        self.capture((F1, 1), (F2, 1), (F2, 0), (F1, 0))
        self.assertEqual(self.e.hotkey_draft["combo"], [F1, F2])
        self.assertEqual(self.label(), "F1 + F2")

    def test_f2_primeiro_e_f1_depois_guarda_a_ordem_de_pressao(self):
        self.capture((F2, 1), (F1, 1), (F1, 0), (F2, 0))
        self.assertEqual(self.e.hotkey_draft["combo"], [F2, F1])

    def test_tecla_sozinha_solta_na_hora_vale_so_ela(self):
        self.capture((F12, 1), (F12, 0))
        self.assertEqual(self.e.hotkey_draft, {"code": F12, "name": "F12", "combo": []})

    def test_tecla_sozinha_segurada_vale_depois_da_espera(self):
        started = time.monotonic()
        self.capture((F12, 1), tail=1.0)         # nunca é solta: a espera de 450 ms decide
        self.assertEqual(self.e.hotkey_draft["code"], F12)
        self.assertEqual(self.e.hotkey_draft["combo"], [])
        self.assertGreaterEqual(time.monotonic() - started, 0.5 + 0.45 - 0.05)

    def test_tecla_sozinha_mostra_que_espera_uma_segunda(self):
        seen = self.capture((F12, 1), spacing=0.05, tail=1.0)
        self.assertIsNotNone(seen["message"])

    def test_modificadora_mais_tecla_continua_fechando_na_hora(self):
        self.capture((CTRL, 1), (ALT, 1), (F5, 1), (F5, 0), (ALT, 0), (CTRL, 0))
        self.assertEqual(self.e.hotkey_draft["combo"], [CTRL, ALT, F5])
        self.assertEqual(self.label(), "CTRL + ALT + F5")

    def test_com_modificadora_a_primeira_tecla_comum_fecha_na_hora(self):
        # limite documentado: Ctrl+F1 já é uma combinação completa; a F2 que vem depois não entra
        self.capture((CTRL, 1), (F1, 1), (F2, 1), (F2, 0), (F1, 0), (CTRL, 0))
        self.assertEqual(self.e.hotkey_draft["combo"], [CTRL, F1])

    def test_tres_teclas_pela_api_direta(self):
        self.assertIsNone(self.e.apply_global_hotkey_capture("F2", F2, {"ctrl": True}, extra_keys=[F1]))
        self.assertEqual(self.e.hotkey_draft["combo"], [CTRL, F1, F2])
        self.assertEqual(self.label(), "CTRL + F1 + F2")
        self.assertIsNotNone(self.e.apply_global_hotkey_capture("F5", F5, {"ctrl": True, "alt": True}, extra_keys=[F1, F2]),
                             "5 teclas passam do limite de 4")

    def test_f1_f2_e_salva_e_volta_na_reabertura(self):
        self.e.apply_global_hotkey_capture("F2", F2, {}, extra_keys=[F1])
        self.assertTrue(self.e.commit_remap_draft())
        saved = json.loads(CONFIG.read_text())
        self.assertEqual(saved["launcher_hotkey_combo"], [F1, F2])
        reopened = cg.Editor()
        try:
            gui_support.pump(300)
            self.assertEqual(reopened.launcher_hotkey_combo, [F1, F2])
            self.assertEqual(reopened.launcher_hotkey_button.get_label(), "F1 + F2")
        finally:
            reopened.win.destroy()

    def test_monitor_aceita_a_combinacao_salva(self):
        self.e.apply_global_hotkey_capture("F2", F2, {}, extra_keys=[F1])
        self.assertTrue(self.e.commit_remap_draft())
        from config.store import ConfigStore
        config = ConfigStore().load()
        self.assertEqual(config["launcher_hotkey_combo"], [F1, F2])
        self.assertEqual(km.global_hotkey_codes(config), set(), "F1 ou F2 sozinhas não abrem o Launcher")
        self.assertTrue(km.combo_triggered(config["launcher_hotkey_combo"], {F1, F2}, F2))


class AtalhosDoSistema(Base):
    def test_ctrl_alt_l_e_recusado_com_o_motivo_e_continua_esperando(self):
        seen = self.capture((CTRL, 1), (ALT, 1), (KEY_L, 1), (KEY_L, 0), (ALT, 0), (CTRL, 0), spacing=0.15)
        self.assertTrue(seen["open"], "a captura segue aberta")
        self.assertIn("travar a tela", seen["message"])
        self.assertEqual(self.e.hotkey_draft["combo"], [], "nada foi escolhido")

    def test_depois_do_atalho_recusado_uma_combinacao_livre_e_aceita(self):
        self.capture((CTRL, 1), (ALT, 1), (KEY_L, 1), (KEY_L, 0), (F5, 1), (F5, 0), (ALT, 0), (CTRL, 0), spacing=0.15)
        self.assertEqual(self.e.hotkey_draft["combo"], [CTRL, ALT, F5])

    def test_ctrl_alt_t_alt_tab_e_ctrl_c_sao_recusados(self):
        for mods, code, key_name, words in (
                ({"ctrl": True, "alt": True}, KEY_T, "t", "terminal"),
                ({"alt": True}, TAB, "Tab", "janela"),
                ({"ctrl": True}, 46, "c", "copiar")):
            error = self.e.apply_global_hotkey_capture(key_name, code, mods)
            self.assertIsNotNone(error, (mods, key_name))
            self.assertIn(words, error)
        self.assertEqual(self.e.hotkey_draft["combo"], [])

    def test_tecla_unica_nao_passa_pela_tabela_do_sistema(self):
        self.assertIsNone(self.e.apply_global_hotkey_capture("t", KEY_T, {}))

    def test_atalho_personalizado_do_sistema_tambem_e_recusado(self):
        from system.desktop.cinnamon import CinnamonDesktop
        saved = self.e.desktop
        self.e.desktop = CinnamonDesktop(lambda: {"ctrl+alt+f5": "atalho do sistema (personalizado custom0)"})
        try:
            error = self.e.apply_global_hotkey_capture("F5", F5, {"ctrl": True, "alt": True})
            self.assertIn("custom0", error)
        finally:
            self.e.desktop = saved
