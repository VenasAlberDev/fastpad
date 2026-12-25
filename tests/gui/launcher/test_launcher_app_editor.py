"""0.11.1: editor do iniciador (outro processo) x Launcher: janela na frente, Configurações com o editor aberto,
Launcher fechado não reaparece preto, sem tooltips com o ponteiro invisível."""
import subprocess
import types
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import app_editor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

CONFIG = {**sample_config(), "confirm_before_launch": True}
CONFIG["applications"] = [
    {"name": "Um", "command": "/bin/true", "arguments": ""},
    {"name": "Dois", "command": "/bin/true", "arguments": ""},
]


class FakeProcess:
    def __init__(self, running=True):
        self.running = running
        self.terminated = False
        self.killed = False
        self.returncode = None

    def poll(self):
        return None if self.running else 0

    def terminate(self):
        self.terminated = True
        self.running = False

    def kill(self):
        self.killed = True
        self.running = False

    def wait(self, timeout=None):
        return 0


def make(mode="keyboard"):
    dialog = launcher_window.ControllerDialog(None, dict(CONFIG), initial_input_mode=mode)
    dialog.show()
    gui_support.pump(250)
    dialog.window_has_focus = True
    return dialog


class SettingsWithEditorOpen(unittest.TestCase):
    def setUp(self):
        self.launched = []
        self.saved = subprocess.Popen
        subprocess.Popen = lambda cmd, **kw: self.launched.append(cmd) or FakeProcess()
        self.dialog = make()

    def tearDown(self):
        subprocess.Popen = self.saved
        if not self.dialog.closed:
            self.dialog.close()

    def with_editor(self):
        process = FakeProcess()
        self.dialog.app_editor_process = process
        self.dialog.app_editor_active = True
        return process

    def test_engrenagem_fecha_o_editor_e_abre_as_configuracoes(self):
        editor = self.with_editor()
        self.dialog.open_settings()
        self.assertTrue(editor.terminated, "o editor tem que ser encerrado (ele segura o lock do configurador)")
        self.assertFalse(self.dialog.app_editor_active)
        self.assertEqual(len(self.launched), 1)
        self.assertTrue(any("fastpad-config" in part for part in self.launched[0]))
        self.assertNotIn("--edit-app-index", self.launched[0])
        self.assertTrue(self.dialog.closed)

    def test_tecla_de_configuracoes_com_editor_aberto(self):
        editor = self.with_editor()
        event = types.SimpleNamespace(keyval=ord("s"), state=0)
        self.dialog.on_key(None, event)
        self.assertTrue(editor.terminated)
        self.assertEqual(len(self.launched), 1)

    def test_botao_do_controle_com_editor_aberto_abre_configuracoes(self):
        editor = self.with_editor()
        select = self.dialog.button_mapping["select"]
        self.dialog.process_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=select, value=1))
        gui_support.pump(300)
        self.assertTrue(editor.terminated)
        self.assertEqual(len(self.launched), 1)

    def test_outros_botoes_continuam_ignorados_com_editor_aberto(self):
        editor = self.with_editor()
        for name in ("confirm", "back", "edit", "close"):
            code = self.dialog.button_mapping[name]
            self.dialog.process_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=1))
        gui_support.pump(300)
        self.assertFalse(editor.terminated)
        self.assertEqual(self.launched, [])
        self.assertFalse(self.dialog.closed)
        self.assertTrue(self.dialog.app_editor_active)
        editor.running = False

    def test_soltar_o_botao_nao_dispara(self):
        editor = self.with_editor()
        select = self.dialog.button_mapping["select"]
        self.dialog.process_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=select, value=0))
        gui_support.pump(200)
        self.assertEqual(self.launched, [])
        editor.running = False

    def test_sem_editor_abrir_configuracoes_continua_igual(self):
        self.dialog.open_settings()
        self.assertEqual(len(self.launched), 1)


class ClosedLauncherDoesNotReappear(unittest.TestCase):
    """Log real: Launcher fechou às 21:39 (abriu as configurações); às 21:41 o editor terminou e o timer
    reconstruiu a janela já fechada: ficou um Launcher preto que só saía com Alt+F4."""

    def test_poll_do_editor_com_launcher_fechado_nao_reconstroi(self):
        dialog = make()
        process = FakeProcess(running=False)
        dialog.app_editor_process = process
        dialog.app_editor_active = True
        rendered = []
        dialog.render_picker = lambda *a, **k: rendered.append(1)
        dialog.close()
        result = dialog._poll_app_editor()
        self.assertEqual(result, GLib.SOURCE_REMOVE)
        self.assertEqual(rendered, [])
        self.assertFalse(dialog.app_editor_active)

    def test_volta_quando_o_editor_solta_a_trava_sem_esperar_o_ultimo_som_dele(self):
        dialog = make()
        self.addCleanup(lambda: dialog.closed or dialog.close())
        process = FakeProcess()
        with mock.patch.object(launcher_window.app_identity, "set_tooltips_enabled"), \
                mock.patch("system.instance.start", return_value=process), \
                mock.patch("system.instance.config_window_is_open") as is_open:
            dialog.edit_selected_app()
            for held, expected in ((False, GLib.SOURCE_CONTINUE), (True, GLib.SOURCE_CONTINUE), (False, GLib.SOURCE_REMOVE)):
                is_open.return_value = held         # ainda abrindo; aberto; fechado, com o processo tocando o som
                self.assertEqual(dialog._poll_app_editor(), expected)
        self.assertFalse(dialog.app_editor_active)
        self.assertFalse(process.terminated or process.killed)

    def test_poll_normal_ainda_restaura_o_launcher(self):
        dialog = make()
        try:
            dialog.app_editor_process = FakeProcess(running=False)
            dialog.app_editor_active = True
            dialog.app_editor_name = "Um"
            self.assertEqual(dialog._poll_app_editor(), GLib.SOURCE_REMOVE)
            self.assertFalse(dialog.app_editor_active)
            self.assertEqual(dialog.mode, "picker")
        finally:
            dialog.close()

    def test_ao_voltar_do_editor_pede_o_foco_ao_gerenciador_de_janelas(self):
        """Beta.11: no lugar de contar `grab_focus()` e `CURRENT_TIME` no código-fonte."""
        for broken in (False, True):            # também quando recarregar as opções falha
            dialog = make()
            try:
                calls = []
                dialog.window.grab_focus = lambda: calls.append("grab_focus")
                dialog.window.get_window().focus = lambda stamp: calls.append(("focus", stamp))
                dialog.app_editor_process = FakeProcess(running=False)
                dialog.app_editor_active = True
                dialog.app_editor_name = "Um"
                failure = RuntimeError("config ilegível") if broken else None
                with mock.patch.object(app_editor.STORE, "load", side_effect=failure,
                                       **({} if broken else {"return_value": dict(CONFIG)})):
                    dialog._poll_app_editor()
                self.assertEqual(calls[:2], ["grab_focus", ("focus", Gdk.CURRENT_TIME)], f"falhando={broken}")
            finally:
                dialog.close()


class Tooltips(unittest.TestCase):
    def tooltips(self, dialog):
        return [b.get_tooltip_text() for b in dialog.app_buttons], [b.get_has_tooltip() for b in dialog.app_buttons]

    def test_modo_controle_nao_tem_texto_de_tooltip_nos_cartoes(self):
        dialog = make("gamepad")
        try:
            texts, has = self.tooltips(dialog)
            self.assertEqual(texts, [None, None])
            self.assertEqual(has, [False, False])
            if dialog.settings_button is not None:
                self.assertFalse(dialog.settings_button.get_has_tooltip())
        finally:
            dialog.close()

    def test_modo_teclado_tem_tooltips(self):
        dialog = make("keyboard")
        try:
            texts, has = self.tooltips(dialog)
            self.assertEqual(texts, ["Abrir Um", "Abrir Dois"])
            self.assertEqual(has, [True, True])
        finally:
            dialog.close()

    def test_trocar_de_modo_liga_e_desliga(self):
        dialog = make("keyboard")
        try:
            dialog.input_tracker.note_gamepad()
            gui_support.pump(200)
            self.assertEqual(self.tooltips(dialog)[0], [None, None])
            dialog.input_tracker.note_keyboard()
            gui_support.pump(200)
            self.assertEqual(self.tooltips(dialog)[0], ["Abrir Um", "Abrir Dois"])
        finally:
            dialog.close()

    def test_cartoes_recriados_no_modo_controle_continuam_sem_tooltip(self):
        dialog = make("gamepad")
        try:
            dialog.render_picker(initial=True)
            gui_support.pump(200)
            self.assertEqual(self.tooltips(dialog)[0], [None, None])
        finally:
            dialog.close()
