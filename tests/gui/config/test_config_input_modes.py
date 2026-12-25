"""0.10.16 item 5 no configurador (GUI real) + redução de relayout por evento de mouse (item 1, achado A)."""
import subprocess
import sys
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from devices.identity import ecodes  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from input import mode as im  # noqa: E402
from ui import hints  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402
from pad_support import translate  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "launcher_hotkey_code": 148,
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
# 0.10.18: a grade tem 10 itens (sem HOME/START); as teclas exibidas são as do mapeamento de teclado.
KEYBOARD_LABELS = {"dpad_up": "↑", "dpad_down": "↓", "dpad_left": "←", "dpad_right": "→",
                   "confirm": "ENTER", "back": "ESC", "close": "X", "edit": "Y",
                   "select": "S", "launcher_shortcut": "TECLA NITRO"}
GAMEPAD_LABELS = {"dpad_up": "↑", "dpad_down": "↓", "dpad_left": "←", "dpad_right": "→",
                  "confirm": "A", "back": "B", "close": "X", "edit": "Y",
                  "select": "SELECT", "launcher_shortcut": "HOME + SELECT + START"}


def labels(editor):
    return {key: button.get_label() for key, button in editor.button_action_key_labels.items()}


def pad(kind, code, value):
    return types.SimpleNamespace(type=kind, code=code, value=value)


class ConfigModes(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, {**BASE, "launcher_tabs": [{"id": "g", "name": "Jogos"}]})
        self.editors = []

    def tearDown(self):
        for editor in self.editors:
            editor.win.destroy()

    def open(self, **kwargs):
        editor = cg.Editor(**kwargs)
        self.editors.append(editor)
        gui_support.pump(400)
        return editor

    def test_padrao_e_teclado_mouse(self):
        self.assertEqual(labels(self.open()), KEYBOARD_LABELS)

    def test_aberto_pelo_controle_ja_mostra_legendas_do_controle(self):
        editor = self.open(input_mode="gamepad")
        self.assertEqual(labels(editor), GAMEPAD_LABELS)

    def test_movimento_real_do_mouse_volta_para_teclado_e_tremor_nao(self):
        editor = self.open(input_mode="gamepad")
        for i in range(40):
            editor.on_mouse_motion(None, types.SimpleNamespace(x_root=300 + i % 2, y_root=300))
        gui_support.pump(100)
        self.assertEqual(labels(editor), GAMEPAD_LABELS, "tremor de 1 px não pode trocar para teclado")
        editor.on_mouse_motion(None, types.SimpleNamespace(x_root=400, y_root=300))
        gui_support.pump(100)
        self.assertEqual(labels(editor), KEYBOARD_LABELS)

    def test_tecla_volta_para_teclado(self):
        editor = self.open(input_mode="gamepad")
        editor.on_keyboard_key(None, types.SimpleNamespace(keyval=0))
        gui_support.pump(100)
        self.assertEqual(labels(editor), KEYBOARD_LABELS)

    def test_botao_do_controle_muda_para_legendas_do_controle(self):
        editor = self.open()
        editor.handle_controller_event(pad(ecodes.EV_KEY, editor.button_mapping["dpad_down"], 1))
        gui_support.pump(150)
        self.assertEqual(labels(editor), GAMEPAD_LABELS)

    def test_controles_da_janela_somem_com_o_controle_e_voltam_com_o_mouse_sem_mudar_de_lugar(self):
        """Beta.13: substitui a busca de `set_opacity(1.0 if visible else 0.0)` no código."""
        editor = self.open()
        buttons = editor.header_control_buttons

        def places():
            return [(b.get_visible(), b.get_allocation().x, b.get_allocation().width) for b in buttons]
        self.assertEqual({round(b.get_opacity()) for b in buttons}, {0}, "abrem escondidos até o mouse mexer")
        hidden = places()
        editor.on_mouse_motion(None, types.SimpleNamespace(x_root=200, y_root=200))
        editor.on_mouse_motion(None, types.SimpleNamespace(x_root=320, y_root=260))
        gui_support.pump(150)
        self.assertEqual({round(b.get_opacity()) for b in buttons}, {1})
        self.assertEqual(places(), hidden, "aparecer não muda o lugar de nada")
        editor.handle_controller_event(pad(ecodes.EV_KEY, editor.button_mapping["dpad_down"], 1))
        gui_support.pump(150)
        self.assertEqual({round(b.get_opacity()) for b in buttons}, {0})
        self.assertTrue(all(b.get_visible() for b in buttons))

    def test_setas_e_tab_do_teclado_levam_o_foco_pela_disposicao(self):
        """Beta.13 (lacuna achada pela quebra proposital K1): o Tab avança como a seta para a direita."""
        from gi.repository import Gdk
        editor = self.open()
        first, second = editor.action_buttons[0], editor.action_buttons[1]

        def press(keyval):
            editor.on_keyboard_key(None, types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0)))
            gui_support.pump(80)
            return editor.win.get_focus()
        first.grab_focus()
        self.assertIs(press(Gdk.KEY_Tab), second)
        self.assertIs(press(Gdk.KEY_Left), first)
        self.assertIs(press(Gdk.KEY_Right), second)
        self.assertIs(press(Gdk.KEY_Up), editor.view, "acima dos botões, a tabela de aplicativos")
        first.grab_focus()
        self.assertIs(press(Gdk.KEY_Down), editor.category_table.rows[0].eye, "abaixo, a tabela das categorias")
        editor.category_table.add_button.grab_focus()
        self.assertIs(press(Gdk.KEY_Down), editor.language_combo, "e, abaixo dela, o idioma")

    def test_tab_no_fim_da_linha_segue_para_a_proxima(self):
        """1.0.0 (Tab "não fez nada", beta.13 4.4): numa linha de um item só, como Idioma, o Tab ficava parado."""
        from gi.repository import Gdk
        editor = self.open()

        def press(keyval):
            editor.on_keyboard_key(None, types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0)))
            gui_support.pump(80)
            return editor.win.get_focus()
        editor.language_combo.grab_focus()
        gui_support.pump(80)
        below = editor.focus_navigator.neighbor(editor.win, editor.language_combo, "down")
        self.assertIsNotNone(below)
        self.assertIs(press(Gdk.KEY_Tab), below, "sem nada à direita, o Tab desce")
        self.assertIs(press(Gdk.KEY_ISO_Left_Tab), editor.language_combo, "Shift+Tab volta")
        visited = [editor.win.get_focus()]
        for _ in range(8):
            visited.append(press(Gdk.KEY_Tab))
        self.assertEqual(len(set(visited)), len(visited), "cada Tab leva a um item novo, sem parar")

    def test_soltar_botao_nao_troca(self):
        editor = self.open()
        editor.handle_controller_event(pad(ecodes.EV_KEY, editor.button_mapping["dpad_down"], 0))
        gui_support.pump(150)
        self.assertEqual(labels(editor), KEYBOARD_LABELS)

    def test_analogico_esquerdo_deliberado_troca_e_ruido_nao(self):
        """Lacuna encontrada na leitura: o caminho por EVENTO do analógico não sinalizava o modo."""
        editor = self.open()
        noise, push = translate((ecodes.EV_ABS, ecodes.ABS_X, 300), (ecodes.EV_ABS, ecodes.ABS_X, 30000))
        editor.handle_controller_event(noise)
        gui_support.pump(150)
        self.assertEqual(labels(editor), KEYBOARD_LABELS)
        editor.handle_controller_event(push)
        gui_support.pump(150)
        self.assertEqual(labels(editor), GAMEPAD_LABELS)

    def test_direcional_hat_troca(self):
        editor = self.open()
        editor.handle_controller_event(*translate((ecodes.EV_ABS, ecodes.ABS_HAT0Y, 1)))
        gui_support.pump(150)
        self.assertEqual(labels(editor), GAMEPAD_LABELS)

    def test_ajuda_acompanha_o_modo(self):
        editor = self.open()
        self.assertEqual(editor.current_help_text(), hints.help_text(im.KEYBOARD, editor.button_mapping, ecodes))
        editor.keyboard_mouse_active = False
        self.assertEqual(editor.current_help_text(), hints.help_text(im.GAMEPAD, editor.button_mapping, ecodes))

    def test_remapear_nao_estraga_as_legendas_do_modo(self):
        """Antes: o fim do diálogo Remapear chamava Button.set_text (inexistente) e forçava nomes do controle."""
        editor = self.open()
        editor.remap_draft = dict(editor.button_mapping)
        editor.remap_draft.update(confirm=305, back=304)
        self.assertTrue(editor.commit_remap_draft())
        gui_support.pump(100)
        self.assertEqual(labels(editor), KEYBOARD_LABELS)
        editor.keyboard_mouse_active = False
        gui_support.pump(100)
        self.assertEqual(labels(editor)["confirm"], "B")
        self.assertEqual(labels(editor)["back"], "A")

    # --- achado A (item 1): nenhum relayout por movimento do mouse
    def test_movimento_do_mouse_nao_recria_os_botoes_nem_relayouta_o_conteudo(self):
        editor = self.open()
        notifications = []
        for button in editor.button_action_key_labels.values():
            button.connect("notify::label", lambda *_: notifications.append(1))
        adjustment = editor.settings_scroll.get_vadjustment()
        relayouts = []
        adjustment.connect("changed", lambda *_: relayouts.append(1))
        for i in range(60):
            editor.on_mouse_motion(None, types.SimpleNamespace(x_root=100 + i * 5, y_root=100))
            editor.on_keyboard_key(None, types.SimpleNamespace(keyval=0))
        gui_support.pump(300)
        self.assertEqual(len(notifications), 0, "set_label redundante recria o rótulo do botão a cada evento")
        self.assertEqual(len(relayouts), 0, "cada evento não pode re-layoutar o conteúdo rolável")

    # --- integração com o Launcher
    def test_open_launcher_repassa_o_modo(self):
        for flag, expected in ((True, "keyboard"), (False, "gamepad")):
            editor = self.open()
            editor.keyboard_mouse_active = flag
            captured = []
            original = subprocess.Popen
            subprocess.Popen = lambda cmd, *a, **k: captured.append(cmd) or types.SimpleNamespace(poll=lambda: None)
            try:
                editor.open_launcher()
            finally:
                subprocess.Popen = original
            self.assertEqual(captured[0][captured[0].index("--input-mode") + 1], expected)

    def test_linha_de_comando_aceita_input_mode(self):
        out = subprocess.run([sys.executable, str(gui_support.SRC / "config_main.py"), "--help"],
                             capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "HOME": str(HOME), "DISPLAY": ":0"})
        self.assertIn("--input-mode", out.stdout)
