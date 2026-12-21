"""0.10.16 item 5 no Launcher (GUI real): todas as legendas acompanham o modo de entrada."""
import subprocess
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from evdev import ecodes  # noqa: E402
from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()
from input import mode as im  # noqa: E402
from ui import hints  # noqa: E402
from pad_support import make_reader, translate  # noqa: E402
from gi.repository import Gdk  # noqa: E402

CONFIG = {**sample_config(), "confirm_before_launch": True}
CONFIG["applications"] = [
    {"name": "Um", "command": "/bin/true", "arguments": ""},
    {"name": "Dois", "command": "/bin/true", "arguments": ""},
]


def key_event(keyval):
    return types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0))


def pad_event(kind, code, value):
    return types.SimpleNamespace(type=kind, code=code, value=value)


def make(mode=None, device_path=None):
    kwargs = {} if mode is None else {"initial_input_mode": mode}
    dialog = launcher_window.ControllerDialog(device_path, dict(CONFIG), **kwargs)
    dialog.show()
    gui_support.pump(250)
    dialog.window_has_focus = True      # sem foco real no X de teste
    return dialog


def hint_text(dialog):
    return dialog.hint_label.get_text()


class LauncherModes(unittest.TestCase):
    def setUp(self):
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            if not dialog.closed:
                dialog.close()

    def dlg(self, *args, **kwargs):
        dialog = make(*args, **kwargs)
        self.dialogs.append(dialog)
        return dialog

    # --- estado inicial
    def test_sem_controle_abre_em_modo_teclado(self):
        d = self.dlg()
        self.assertEqual(d.input_tracker.mode, im.KEYBOARD)
        self.assertEqual(hint_text(d), hints.picker_hint(im.KEYBOARD))
        self.assertTrue(d.settings_key_hint.get_visible(), "a tecla de Configurações (remapeável) aparece sob a engrenagem")
        self.assertEqual(d.settings_key_hint.get_text(), "S")
        self.assertEqual(d.settings_button.get_tooltip_text(), "Configurações (S)")

    def test_aberto_pelo_controle_mostra_legendas_do_controle(self):
        d = self.dlg(im.GAMEPAD)
        self.assertEqual(hint_text(d), hints.picker_hint(im.GAMEPAD, d.button_mapping, ecodes))
        self.assertTrue(d.settings_key_hint.get_visible())
        self.assertEqual(d.settings_key_hint.get_text(), "SEL")
        # 0.11.1: no modo controle o ponteiro está invisível e NÃO pode haver tooltip (a descrição azul aparecia
        # sobre o widget onde o ponteiro parou); o texto do modo controle só vale se o modo voltar a teclado/mouse.
        self.assertIsNone(d.settings_button.get_tooltip_text())
        self.assertEqual(hints.settings_tooltip(im.GAMEPAD, d.button_mapping, ecodes), "Configurações (Select)")

    def test_so_uma_linha_de_ajuda_nunca_as_duas(self):
        for mode in (im.KEYBOARD, im.GAMEPAD):
            d = self.dlg(mode)
            text = hint_text(d)
            self.assertNotIn("Teclado:", text)
            self.assertNotIn("Controle:", text)
            self.assertEqual(text.count("\n"), 0)

    # --- transições
    def test_tecla_troca_para_teclado_e_atualiza_tudo(self):
        d = self.dlg(im.GAMEPAD)
        d.on_key(None, key_event(Gdk.KEY_Right))
        gui_support.pump(50)
        self.assertEqual(d.input_tracker.mode, im.KEYBOARD)
        self.assertEqual(hint_text(d), hints.picker_hint(im.KEYBOARD))
        self.assertTrue(d.settings_key_hint.get_visible())
        self.assertEqual(d.settings_key_hint.get_text(), "S")
        self.assertEqual(d.settings_button.get_tooltip_text(), "Configurações (S)")

    def test_movimento_real_do_mouse_troca_e_tremor_nao(self):
        d = self.dlg(im.GAMEPAD)
        for i in range(30):
            d.on_mouse_motion(None, types.SimpleNamespace(x_root=200 + i % 2, y_root=200))
        gui_support.pump(50)
        self.assertEqual(d.input_tracker.mode, im.GAMEPAD, "tremor de 1 px não pode trocar de modo")
        d.on_mouse_motion(None, types.SimpleNamespace(x_root=260, y_root=200))
        gui_support.pump(50)
        self.assertEqual(d.input_tracker.mode, im.KEYBOARD)
        self.assertEqual(hint_text(d), hints.picker_hint(im.KEYBOARD))

    def test_botao_do_controle_volta_para_legendas_do_controle(self):
        d = self.dlg(im.KEYBOARD)
        d.process_event(pad_event(ecodes.EV_KEY, d.button_mapping["dpad_left"], 1))
        gui_support.pump(150)
        self.assertEqual(d.input_tracker.mode, im.GAMEPAD)
        self.assertEqual(hint_text(d), hints.picker_hint(im.GAMEPAD, d.button_mapping, ecodes))
        self.assertTrue(d.settings_key_hint.get_visible())

    def test_soltar_botao_nao_conta_como_uso_do_controle(self):
        d = self.dlg(im.KEYBOARD)
        d.process_event(pad_event(ecodes.EV_KEY, d.button_mapping["dpad_left"], 0))
        gui_support.pump(100)
        self.assertEqual(d.input_tracker.mode, im.KEYBOARD)

    def test_analogico_em_repouso_nao_troca_mas_movimento_deliberado_sim(self):
        d = self.dlg(im.KEYBOARD)
        d.reader, _pad = make_reader()
        noise, push = translate((ecodes.EV_ABS, ecodes.ABS_X, 400), (ecodes.EV_ABS, ecodes.ABS_X, 30000))
        d.process_event(noise)      # ~1 %: ruído
        gui_support.pump(100)
        self.assertEqual(d.input_tracker.mode, im.KEYBOARD)
        d.process_event(push)    # empurrão deliberado
        gui_support.pump(150)
        self.assertEqual(d.input_tracker.mode, im.GAMEPAD)

    def test_ponteiro_some_com_controle_e_volta_com_mouse(self):
        d = self.dlg(im.KEYBOARD)
        d.process_event(pad_event(ecodes.EV_KEY, d.button_mapping["dpad_left"], 1))
        gui_support.pump(150)
        self.assertTrue(d.pointer.hidden)
        d.on_mouse_motion(None, types.SimpleNamespace(x_root=10, y_root=10))
        d.on_mouse_motion(None, types.SimpleNamespace(x_root=90, y_root=10))
        gui_support.pump(50)
        self.assertFalse(d.pointer.hidden)

    # --- tela de confirmação
    def to_confirmation(self, d):
        d.choose_app(0)
        gui_support.pump_until(lambda: d.mode == "confirm" and not d.view_transitioning, 2000)
        gui_support.pump(100)
        self.assertEqual(d.mode, "confirm")

    def test_confirmacao_em_cada_modo(self):
        d = self.dlg(im.KEYBOARD)
        self.to_confirmation(d)
        self.assertEqual(hint_text(d), hints.confirm_hint(im.KEYBOARD))
        self.assertEqual(d.confirm_glyph_label.get_text(), "X")
        self.assertIsNone(d.settings_button, "engrenagem não existe na confirmação")
        d.process_event(pad_event(ecodes.EV_KEY, d.button_mapping["dpad_left"], 1))
        gui_support.pump(150)
        self.assertEqual(hint_text(d), hints.confirm_hint(im.GAMEPAD, d.button_mapping, ecodes))
        self.assertEqual(d.confirm_glyph_label.get_text(), hints.confirm_glyph(im.GAMEPAD, d.button_mapping, ecodes))

    def test_modo_persiste_ao_reconstruir_as_telas(self):
        d = self.dlg(im.GAMEPAD)
        d.on_key(None, key_event(Gdk.KEY_Right))
        self.to_confirmation(d)
        self.assertEqual(hint_text(d), hints.confirm_hint(im.KEYBOARD))
        d.back_to_picker()
        gui_support.pump_until(lambda: d.mode == "picker" and not d.view_transitioning, 2000)
        gui_support.pump(100)
        self.assertEqual(hint_text(d), hints.picker_hint(im.KEYBOARD))
        self.assertEqual(d.settings_key_hint.get_text(), "S")

    def test_remapeamento_aparece_nas_legendas_do_controle(self):
        config = dict(CONFIG)
        config["button_mapping"] = {**DEFAULT_BUTTON_MAPPING, "confirm": 305, "back": 304}
        d = launcher_window.ControllerDialog(None, config, initial_input_mode=im.GAMEPAD)
        self.dialogs.append(d)
        d.show()
        gui_support.pump(250)
        self.assertIn("B: abrir", hint_text(d))
        self.assertIn("A: sair", hint_text(d))

    # --- passagem do modo ao configurador
    def capture_popen(self, d, action):
        captured = []
        original = subprocess.Popen
        subprocess.Popen = lambda cmd, *a, **k: captured.append(cmd) or types.SimpleNamespace(poll=lambda: None)
        try:
            action()
        finally:
            subprocess.Popen = original
        self.assertEqual(len(captured), 1)
        return captured[0]

    def test_configurador_recebe_o_modo_atual(self):
        for mode in (im.KEYBOARD, im.GAMEPAD):
            d = self.dlg(mode)
            command = self.capture_popen(d, d.open_settings)
            self.assertEqual(command[command.index("--input-mode") + 1], mode)

    def test_editor_do_iniciador_recebe_o_modo_atual(self):
        d = self.dlg(im.GAMEPAD)
        command = self.capture_popen(d, d.edit_selected_app)
        self.assertEqual(command[command.index("--input-mode") + 1], im.GAMEPAD)
        self.assertIn("--edit-app-index", command)
