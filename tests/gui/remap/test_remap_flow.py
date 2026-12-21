"""0.10.21: texto único da captura, clique na grade abre Remapear + captura da ação, Launcher sem controle."""
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from app_info import APP_VERSION  # noqa: E402
from system import instance  # noqa: E402
from devices.identity import ecodes  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from devices import key_reader as key_capture  # noqa: E402
from input import keyboard as km  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cl.initialize_runtime_dependencies()
REAL = key_capture.KeyCapture
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def label_texts(root):
    found = []

    def walk(widget):
        if isinstance(widget, Gtk.Label):
            found.append(widget.get_text())
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                walk(child)
    if root is not None:
        walk(root)
    return found


class Base(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.pump(400)
        self.calls = []

    def tearDown(self):
        self.e.win.destroy()


class CaptureText(Base):
    def run_with_dialog(self, start, getter):
        seen = {}

        def look():
            dialog = getter()
            if dialog is None:
                return True
            # fora o botão "Cancelar": o pedido e, desde a beta.7, a versão no canto
            seen["texts"] = [t for t in label_texts(dialog.get_content_area()) if t != "Cancelar"]
            dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(300, look)
        GLib.timeout_add(5000, lambda: (getter() and getter().response(Gtk.ResponseType.CANCEL), False)[1])
        start()
        return seen.get("texts")

    def test_captura_de_botao_do_controle_so_diz_aguardando_input_e_a_versao(self):
        dialog = self.e.build_remap_dialog("gamepad")
        dialog.show_all()
        try:
            texts = self.run_with_dialog(lambda: self.e._begin_button_capture("confirm"), lambda: self.e.capture_dialog)
            self.assertEqual(sorted(t for t in texts if t.strip()), sorted(["Aguardando Input...", f"v{APP_VERSION}"]))
        finally:
            dialog.destroy()

    def test_captura_de_tecla_so_diz_aguardando_input_e_a_versao(self):
        dialog = self.e.build_remap_dialog("keyboard")
        dialog.show_all()
        try:
            texts = self.run_with_dialog(lambda: self.e._begin_keyboard_capture("confirm"),
                                         lambda: self.e.keyboard_capture_dialog)
            self.assertEqual(sorted(t for t in texts if t.strip()), sorted(["Aguardando Input...", f"v{APP_VERSION}"]))
        finally:
            dialog.destroy()

    def test_captura_do_atalho_global_tambem(self):
        dialog = self.e.build_remap_dialog("keyboard")
        dialog.show_all()
        original = key_capture.KeyCapture
        # nunca ler os /dev/input reais do usuário em teste: leitor sem dispositivos
        key_capture.KeyCapture = lambda cb: REAL(cb, list_devices=lambda: [], open_device=lambda p: None)
        try:
            texts = self.run_with_dialog(self.e._begin_global_hotkey_capture, lambda: self.e.keyboard_capture_dialog)
            self.assertEqual(sorted(t for t in texts if t.strip()), sorted(["Aguardando Input...", f"v{APP_VERSION}"]))
        finally:
            key_capture.KeyCapture = original
            dialog.destroy()



class GridClickCapturesDirectly(Base):
    """Clique num botão da grade: abre o Remapear e já a captura daquela ação."""

    def stub_captures(self):
        def pad(key):
            self.calls.append(("pad", key))
            self.e.active_remap_dialog.response(Gtk.ResponseType.CANCEL)

        def keyboard(key):
            self.calls.append(("kb", key))
            self.e.active_remap_dialog.response(Gtk.ResponseType.CANCEL)
        self.e._begin_button_capture = pad
        self.e._on_keyboard_row_clicked = keyboard

    def when(self, ready, act, settle_ms=0, limit_ms=10000):
        """Chama `act` quando `ready()` valer (mais `settle_ms`). Com tempo fixo, a máquina ocupada abria a captura depois
        do evento e o teste esperava para sempre; aqui, vencido o prazo, fecha o que estiver aberto e a falha aparece."""
        left = [limit_ms // 50]

        def check():
            if ready():
                GLib.timeout_add(settle_ms, lambda: (act(), False)[1])
                return False
            left[0] -= 1
            if left[0]:
                return True
            self.calls.append("prazo vencido")
            for dialog in (self.e.capture_dialog, self.e.active_remap_dialog):
                if dialog is not None:
                    dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(50, check)

    def capture_open(self):
        return self.e.capture_dialog is not None

    def capture_closed(self):
        return self.e.capture_dialog is None

    def click(self, key, keyboard_mode):
        self.e.keyboard_mouse_active = keyboard_mode
        self.e.button_action_key_labels[key].clicked()

    def test_modo_controle_abre_a_captura_do_botao_da_acao(self):
        self.stub_captures()
        expected = {"confirm": "confirm", "back": "back", "close": "close", "edit": "edit", "select": "select",
                    "dpad_up": "dpad_up", "dpad_down": "dpad_down", "dpad_left": "dpad_left",
                    "dpad_right": "dpad_right", "launcher_shortcut": "home"}
        for key, pad_key in expected.items():
            self.calls.clear()
            self.click(key, keyboard_mode=False)
            self.assertEqual(self.calls, [("pad", pad_key)], key)

    def test_modo_teclado_abre_a_captura_da_tecla_da_acao(self):
        self.stub_captures()
        expected = {"confirm": "confirm", "back": "back", "close": "close", "edit": "edit", "select": "settings",
                    "dpad_up": "up", "dpad_down": "down", "dpad_left": "left", "dpad_right": "right",
                    "launcher_shortcut": km.GLOBAL_ACTION}
        for key, action in expected.items():
            self.calls.clear()
            self.click(key, keyboard_mode=True)
            self.assertEqual(self.calls, [("kb", action)], key)

    def test_botao_remapear_abre_so_o_dialogo_sem_captura(self):
        self.stub_captures()
        GLib.timeout_add(900, lambda: (self.e.active_remap_dialog.response(Gtk.ResponseType.CANCEL), False)[1])
        self.e.remap_button.clicked()
        self.assertEqual(self.calls, [])

    def test_captura_real_pelo_controle_atribui_e_o_dialogo_continua_aberto_para_salvar(self):
        # sem stub: a captura de verdade espera um botão do controle; entregamos o evento como o leitor faria
        self.e.keyboard_mouse_active = False
        code = 310                                                      # LB

        def press():
            self.e.handle_controller_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=1))
            self.when(self.capture_closed, finish, settle_ms=300)

        def finish():
            self.calls.append(("dialog-open", self.e.active_remap_dialog is not None,
                               self.e.remap_draft["confirm"]))
            self.e.active_remap_dialog.response(Gtk.ResponseType.CANCEL)
        self.when(self.capture_open, press, settle_ms=300)
        self.e.button_action_key_labels["confirm"].clicked()
        self.assertEqual(self.calls, [("dialog-open", True, 310)])

    def test_cancelar_a_captura_deixa_o_remapear_aberto(self):
        self.e.keyboard_mouse_active = False

        def cancel_capture():
            self.e.capture_dialog.response(Gtk.ResponseType.CANCEL)
            self.when(self.capture_closed, finish, settle_ms=300)

        def finish():
            self.calls.append(self.e.active_remap_dialog is not None)
            self.e.active_remap_dialog.response(Gtk.ResponseType.CANCEL)
        self.when(self.capture_open, cancel_capture, settle_ms=300)
        self.e.button_action_key_labels["back"].clicked()
        self.assertEqual(self.calls, [True])


class LauncherWithoutController(unittest.TestCase):
    """Log real: "Nenhum controle acessível foi encontrado" derrubava o Abrir Launcher das configurações."""

    def run_open(self, devices):
        shown, created = [], []
        originals = (cl.evdev.list_devices, cl.ControllerDialog, cl.Gtk.main, cl.is_gamepad)

        class FakeDialog:
            def __init__(self, path, config, **kwargs):
                created.append((path, dict(config), kwargs))

            def show(self):
                shown.append(True)
        cl.evdev.list_devices = lambda: devices
        cl.ControllerDialog = FakeDialog
        cl.Gtk.main = lambda: None
        try:
            result = cl.open_launcher_once(None, "keyboard")
        finally:
            cl.evdev.list_devices, cl.ControllerDialog, cl.Gtk.main, cl.is_gamepad = originals
            for _path, _config, kwargs in created:
                instance.release_prompt_lock(kwargs["prompt_lock_fd"])     # o fake nunca fecha: solta o lock do teste
        return result, shown, created

    def test_sem_nenhum_dispositivo_abre_em_modo_teclado(self):
        result, shown, created = self.run_open([])
        self.assertEqual(result, 0)
        self.assertEqual(shown, [True])
        path, config, kwargs = created[0]
        self.assertIsNone(path, "sem controle: o Launcher abre sem dispositivo")
        self.assertNotIn("_active_device_fingerprint", config)
        self.assertEqual(kwargs["initial_input_mode"], "keyboard")

    def test_dispositivos_ilegiveis_tambem_nao_impedem_a_abertura(self):
        result, shown, created = self.run_open(["/dev/input/event-que-nao-existe"])
        self.assertEqual(result, 0)
        self.assertIsNone(created[0][0])
