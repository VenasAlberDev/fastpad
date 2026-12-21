"""0.10.21: captura de teclas pelo evdev (teclas que o X11 não vê, como a NitroSense = 425) e atalho global."""
import json
import os
import time
import types
import unittest

import gui_support
from gui_support import wait_for

HOME = gui_support.bootstrap()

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
    "launcher_hotkey_code": 148,
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
CTRL, ALT, KEY_L, NITRO, PRESENTATION, F12 = 29, 56, 38, 148, 425, 88
EV_KEY = key_capture.EV_KEY
REAL_KEY_CAPTURE = key_capture.KeyCapture      # key_capture É este módulo: guarda a classe antes de trocá-la


class FakeDevice:
    def __init__(self, keys, name="teclado-falso"):
        self.keys, self.name, self.queue = keys, name, []
        self.fd, self._w = os.pipe()
        self.closed = False

    def capabilities(self):
        return {EV_KEY: list(self.keys)}

    def push(self, code, value=1):
        self.queue.append(types.SimpleNamespace(type=EV_KEY, code=code, value=value))
        os.write(self._w, b"x")

    def read(self):
        os.read(self.fd, 4096)
        events, self.queue[:] = list(self.queue), []
        return events

    def close(self):
        self.closed = True


def make_capture(devices, sink):
    paths = list(devices)

    def opener(path):
        device = devices[path]
        if device is None:
            raise PermissionError(path)
        return device
    return REAL_KEY_CAPTURE(lambda code, held: sink.append((code, set(held))),
                                  list_devices=lambda: paths, open_device=opener)


class Reader(unittest.TestCase):
    def test_recusa_mouse_touchpad_e_controle(self):
        self.assertTrue(key_capture.accepts_device([30, 44, 28]))             # teclado
        self.assertTrue(key_capture.accepts_device([PRESENTATION, NITRO]))    # botões de atalho do notebook
        self.assertFalse(key_capture.accepts_device([0x110, 0x111]))          # mouse
        self.assertFalse(key_capture.accepts_device([0x130, 0x131]))          # controle
        self.assertFalse(key_capture.accepts_device([0x14A, 30]))             # touchpad
        self.assertFalse(key_capture.accepts_device([]))

    def test_entrega_cada_tecla_com_as_que_ja_estavam_seguradas(self):
        keyboard = FakeDevice([30, KEY_L, CTRL, ALT])
        got = []
        capture = make_capture({"/dev/a": keyboard}, got)
        self.assertEqual(capture.start(), 1)
        try:
            for code, value in ((CTRL, 1), (ALT, 1), (KEY_L, 1), (KEY_L, 0), (ALT, 0), (CTRL, 0), (KEY_L, 1)):
                keyboard.push(code, value)
                time.sleep(0.03)
            wait_for(lambda: len(got) >= 4)       # a última tecla chega por último: depois dela nada mais vem
        finally:
            capture.stop()
        self.assertEqual(got, [(CTRL, set()), (ALT, {CTRL}), (KEY_L, {CTRL, ALT}), (KEY_L, set())])

    def test_repeticao_automatica_e_soltar_nao_contam(self):
        keyboard = FakeDevice([30])
        got = []
        capture = make_capture({"/dev/a": keyboard}, got)
        capture.start()
        try:
            for value in (1, 2, 2, 2, 0):
                keyboard.push(30, value)
                time.sleep(0.03)
            time.sleep(0.3)
        finally:
            capture.stop()
        self.assertEqual(got, [(30, set())])

    def test_ignora_o_que_nao_e_tecla_e_dispositivos_sem_permissao(self):
        denied, mouse, pad = None, FakeDevice([0x110]), FakeDevice([0x130])
        nitro = FakeDevice([NITRO, PRESENTATION])
        got = []
        capture = make_capture({"/dev/negado": denied, "/dev/mouse": mouse, "/dev/pad": pad, "/dev/nitro": nitro}, got)
        self.assertEqual(capture.start(), 1, "só o dispositivo de teclas legível é lido")
        try:
            nitro.queue.append(types.SimpleNamespace(type=2, code=0, value=5))      # EV_REL: ignorado
            os.write(nitro._w, b"x")
            nitro.push(PRESENTATION)
            wait_for(lambda: got)                 # o EV_REL, enfileirado antes, já foi lido e ignorado
        finally:
            capture.stop()
        self.assertEqual(got, [(PRESENTATION, set())])
        self.assertTrue(mouse.closed and pad.closed, "dispositivos recusados são fechados")

    def test_stop_fecha_os_dispositivos(self):
        keyboard = FakeDevice([30])
        capture = make_capture({"/dev/a": keyboard}, [])
        capture.start()
        capture.stop()
        wait_for(lambda: keyboard.closed)
        self.assertTrue(keyboard.closed)

    def test_em_teste_o_leitor_padrao_nao_toca_nos_dispositivos_reais(self):
        self.assertTrue(os.environ.get("FASTPAD_NO_EVDEV_CAPTURE"))
        self.assertEqual(REAL_KEY_CAPTURE(lambda *a: None).start(), 0)

    def test_sem_nenhum_dispositivo_devolve_zero_sem_levantar(self):
        capture = REAL_KEY_CAPTURE(lambda *a: None, list_devices=lambda: [], open_device=lambda p: None)
        self.assertEqual(capture.start(), 0)
        capture.stop()


class Base(unittest.TestCase):
    config = BASE

    def setUp(self):
        gui_support.write_config(HOME, self.config)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.wait_shown(self.e.win)
        self.dialog = self.e.build_remap_dialog("keyboard")
        self.dialog.show_all()
        gui_support.pump(300)
        self.keyboard = FakeDevice([30, KEY_L, CTRL, ALT, F12, NITRO, PRESENTATION, 28])
        key_capture.KeyCapture = lambda callback: REAL_KEY_CAPTURE(
            callback, list_devices=lambda: ["/dev/fake"], open_device=lambda _p: self.keyboard)

    def tearDown(self):
        key_capture.KeyCapture = REAL_KEY_CAPTURE
        self.dialog.destroy()
        self.e.win.destroy()

    def capture(self, *events, spacing=0.12, start=0.5):
        """Abre a captura do atalho global e, depois de `start` s, injeta (código, valor) no teclado falso."""
        import threading

        def feed():
            time.sleep(start)
            for code, value in events:
                self.keyboard.push(code, value)
                time.sleep(spacing)
        threading.Thread(target=feed, daemon=True).start()
        GLib.timeout_add(int((start + spacing * (len(events) + 2)) * 1000) + 3000, self._give_up)
        self.e._begin_global_hotkey_capture()

    def _give_up(self):
        dialog = getattr(self.e, "keyboard_capture_dialog", None)
        if dialog is not None:
            dialog.response(Gtk.ResponseType.CANCEL)
        return False


class GlobalCaptureViaEvdev(Base):
    def test_tecla_nitro_alias_425_e_captada_mesmo_o_x11_nao_vendo(self):
        self.e.apply_global_hotkey_capture("F12", F12, {})        # o usuário "tirou" a Nitro
        self.capture((PRESENTATION, 1), (PRESENTATION, 0))
        self.assertEqual(self.e.hotkey_draft, {"code": PRESENTATION, "name": "", "combo": []})
        self.assertEqual(self.e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label(), "TECLA NITRO")

    def test_tecla_nitro_148_tambem(self):
        self.e.apply_global_hotkey_capture("F12", F12, {})
        self.capture((NITRO, 1), (NITRO, 0))
        self.assertEqual(self.e.hotkey_draft, {"code": NITRO, "name": "", "combo": []})

    def test_salvar_a_nitro_de_volta_reabilita_148_e_425_no_monitor(self):
        self.e.apply_global_hotkey_capture("F12", F12, {})
        self.assertTrue(self.e.commit_remap_draft())
        self.assertEqual(km.global_hotkey_codes(json.loads(CONFIG.read_text())), {F12})
        self.capture((PRESENTATION, 1), (PRESENTATION, 0))
        self.assertTrue(self.e.commit_remap_draft())
        saved = json.loads(CONFIG.read_text())
        self.assertEqual(km.global_hotkey_codes(saved), {NITRO, PRESENTATION})
        self.assertEqual(saved["launcher_hotkey_combo"], [])

    def test_tecla_comum_pelo_evdev_ganha_o_nome_gdk(self):
        self.capture((F12, 1), (F12, 0))
        self.assertEqual(self.e.hotkey_draft, {"code": F12, "name": "F12", "combo": []})

    def test_combinacao_pelo_evdev(self):
        # 0.12.0: Ctrl+Alt+L trava a tela no Cinnamon e é recusada; a combinação do teste é Ctrl+Alt+F12
        self.capture((CTRL, 1), (ALT, 1), (F12, 1), (F12, 0), (ALT, 0), (CTRL, 0))
        self.assertEqual(self.e.hotkey_draft["combo"], [CTRL, ALT, F12])
        self.assertEqual(self.e.keyboard_capture_buttons[km.GLOBAL_ACTION].get_label(), "CTRL + ALT + F12")

    def test_combinacao_com_nitro_como_tecla_principal(self):
        self.capture((CTRL, 1), (PRESENTATION, 1), (PRESENTATION, 0), (CTRL, 0))
        self.assertEqual(self.e.hotkey_draft["combo"], [CTRL, PRESENTATION])
        self.assertEqual(self.e.hotkey_draft["code"], PRESENTATION)

    def test_so_modificadora_espera_e_mostra_o_que_ja_foi_segurado(self):
        seen = {}

        def look():
            message = self.e.keyboard_capture_message
            seen["text"] = message.get_text()
            seen["open"] = self.e.keyboard_capture_dialog is not None
            return False
        GLib.timeout_add(1100, look)
        self.capture((CTRL, 1), (ALT, 1), spacing=0.1)
        self.assertTrue(seen["open"])
        self.assertTrue(seen["text"].startswith("CTRL + ALT + …"), seen)
        self.assertEqual(self.e.hotkey_draft["code"], NITRO, "nada foi escolhido: continua o padrão")

    def test_tecla_em_conflito_mostra_o_motivo_e_continua_esperando(self):
        # 28 = Enter, que é "Confirmar" dentro do Launcher; depois uma tecla livre
        self.capture((28, 1), (28, 0), (F12, 1), (F12, 0), spacing=0.4)
        self.assertEqual(self.e.hotkey_draft["name"], "F12")

    def test_o_gtk_continua_funcionando_sem_nenhum_dispositivo_evdev(self):
        key_capture.KeyCapture = lambda callback: REAL_KEY_CAPTURE(
            callback, list_devices=lambda: [], open_device=lambda _p: None)
        self.e.keyboard_capture_message = None
        # sem evdev, o caminho GTK (teclas visíveis ao X11) segue valendo
        self.assertIsNone(self.e.apply_global_hotkey_capture("F11", 95, {}))
        self.assertEqual(self.e.hotkey_draft["name"], "F11")

    def test_nomes_gdk_por_codigo_evdev(self):
        self.assertEqual(cg.Editor.gdk_name_for_evdev_code(F12), "F12")
        self.assertEqual(cg.Editor.gdk_name_for_evdev_code(KEY_L), "l")
        self.assertEqual(cg.Editor.gdk_name_for_evdev_code(PRESENTATION), "")
        self.assertEqual(cg.Editor.gdk_name_for_evdev_code(NITRO), "")
        self.assertEqual(cg.Editor.gdk_name_for_evdev_code(0x2f0), "", "acima de 247 o X11 não nomeia")

    def test_codigo_modificador_ou_invalido_e_recusado(self):
        self.assertIsNotNone(self.e.apply_global_hotkey_capture("", CTRL, {}))
        self.assertIsNotNone(self.e.apply_global_hotkey_capture("", 0, {}))
        self.assertIsNotNone(self.e.apply_global_hotkey_capture("", None, {}))
        self.assertIsNotNone(self.e.apply_global_hotkey_capture("", 5000, {}))
        self.assertEqual(self.e.hotkey_draft["code"], NITRO)

    def test_leitor_e_parado_e_dispositivo_fechado_ao_terminar(self):
        self.capture((F12, 1), (F12, 0))
        wait_for(lambda: self.keyboard.closed)
        self.assertTrue(self.keyboard.closed)
