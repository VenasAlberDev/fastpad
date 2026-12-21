"""Atalhos próprios de um aplicativo no "Configurar iniciador": escolher, remover, conflitos e gravar."""
import json
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from devices import key_reader  # noqa: E402
from devices.identity import ecodes  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.common.focus_navigator import read_layout  # noqa: E402
from ui.config import window as cg  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = HOME / ".config" / "fastpad" / "config.json"
KEY_A, CTRL, SHIFT, F5, F9, F12 = 30, 29, 42, 63, 67, 88
REAL_KEY_CAPTURE = key_reader.KeyCapture
A, LB, RB, SELECT, START = 304, 310, 311, 314, 315


class Base(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, {
            "config_version": 13, "any_controller": True, "confirm_before_launch": True, "debug_logging": False,
            "default_application": "Jogos", "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
            "launcher_hotkey_code": F12, "launcher_hotkey_name": "F12",
            "applications": [
                {"name": "Jogos", "command": "/bin/true", "arguments": ""},
                {"name": "Filmes", "command": "/bin/true", "arguments": "",
                 "shortcut_keys": [CTRL, F9], "shortcut_buttons": [SELECT, LB]},
            ]})
        self.e = cg.Editor()
        self.e.desktop = types.SimpleNamespace(shortcuts=lambda: {})
        # nunca ler os teclados reais: quem estiver digitando no computador entraria na captura
        key_reader.KeyCapture = lambda callback: types.SimpleNamespace(start=lambda: None, stop=lambda: None)
        self.e.win.resize(1100, 800)
        gui_support.wait_shown(self.e.win)

    def tearDown(self):
        key_reader.KeyCapture = REAL_KEY_CAPTURE
        self.e.win.destroy()

    def edit(self, index, *steps, save=True):
        """Abre o iniciador de verdade, faz os passos (um por vez, com a tela viva) e salva ou cancela."""
        failures = []

        def run():
            try:
                for step in steps:
                    step()
                    gui_support.pump(80)
            except Exception as error:                  # o erro não pode deixar o diálogo aberto
                failures.append(error)
            self.e.active_app_dialog.response(Gtk.ResponseType.OK if save and not failures else Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(250, run)
        self.e.view.get_selection().select_path(Gtk.TreePath.new_from_indices([index]))
        self.e.edit_app()
        if failures:
            raise failures[0]

    @property
    def parts(self):
        return self.e.app_shortcut_draft["parts"]

    def send(self, code, value):
        self.e.handle_controller_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))

    def press_keys(self, *codes):
        self.capture("keys", [lambda code=code: self.e._global_key_down(code, self.e.gdk_name_for_evdev_code(code))
                              for code in codes] + [lambda: self.e._global_key_up(codes[-1])])

    def press_buttons(self, *codes):
        self.capture("buttons", [lambda code=code: self.send(code, 1) for code in codes]
                     + [lambda code=code: self.send(code, 0) for code in reversed(codes)])

    def capture(self, kind, events):
        """Aperta o botão da tela, injeta os eventos e guarda a mensagem se a captura continuar aberta."""
        self.refusal = None
        queue = list(events)

        def dialog():
            return self.e.keyboard_capture_dialog if kind == "keys" else self.e.capture_dialog

        def step():
            if dialog() is None:
                return False
            if queue:
                try:
                    queue.pop(0)()
                except Exception:
                    dialog().response(Gtk.ResponseType.CANCEL)      # sem isto a captura ficaria aberta para sempre
                    raise
                return True
            label = self.e.keyboard_capture_message if kind == "keys" else self.e.capture_progress
            self.refusal = label.get_text()
            dialog().response(Gtk.ResponseType.CANCEL)
            return False
        self.use(kind)                  # antes de agendar: isto processa eventos, e o passo rodaria sem a captura aberta
        GLib.timeout_add(60, step)
        self.parts["choose"].clicked()

    def use(self, kind):
        """Passa para o teclado ou para o controle: o campo único acompanha."""
        self.e.keyboard_mouse_active = kind == "keys"
        gui_support.pump(50)

    def shortcuts(self, index):
        row = self.e.collect_config()["applications"][index]
        return row["shortcut_keys"], row["shortcut_buttons"]


class Escolher(Base):
    def test_teclas_e_botoes_escolhidos_vao_para_o_arquivo(self):
        seen = []
        shown = lambda: seen.append(self.parts["choose"].get_label())       # noqa: E731
        self.edit(0, lambda: self.press_keys(CTRL, F5), shown, lambda: self.press_buttons(LB, RB), shown)
        self.assertEqual(seen, ["CTRL + F5", "LB + RB"])
        self.assertEqual(self.shortcuts(0), ([CTRL, F5], [LB, RB]))
        self.e._save(self.e.collect_config())
        gui_support.pump(200)
        saved = json.loads(CONFIG.read_text())["applications"]
        self.assertEqual((saved[0]["shortcut_keys"], saved[0]["shortcut_buttons"]), ([CTRL, F5], [LB, RB]))
        self.assertEqual(saved[1]["shortcut_keys"], [CTRL, F9], "o do outro aplicativo não muda")

    def test_cancelar_o_iniciador_nao_muda_nada(self):
        self.edit(0, lambda: self.press_keys(CTRL, F5), save=False)
        self.assertEqual(self.shortcuts(0), ([], []))
        self.assertIsNone(self.e.app_shortcut_draft)

    def test_remover_apaga_e_o_foco_nao_se_perde(self):
        seen = []
        self.edit(1, lambda: self.parts["clear"].grab_focus(), lambda: self.parts["clear"].clicked(),
                  lambda: seen.extend([self.parts["choose"].get_label(), self.parts["clear"].get_sensitive(),
                                       self.parts["choose"].is_focus()]))
        self.assertEqual(seen, ["NENHUM", False, True])
        self.assertEqual(self.shortcuts(1), ([], [SELECT, LB]))

    def test_remover_pelo_controle_apaga_so_os_botoes(self):
        self.edit(1, lambda: self.use("buttons"), lambda: self.parts["clear"].clicked())
        self.assertEqual(self.shortcuts(1), ([CTRL, F9], []))

    def test_o_campo_acompanha_o_modo_e_o_foco_nao_se_perde(self):
        seen = []

        def look():
            seen.append((self.parts["title"].get_text(), self.parts["choose"].get_label()))
        self.edit(1, look, lambda: self.use("buttons"), look, lambda: self.parts["clear"].clicked(),
                  lambda: self.use("keys"), lambda: self.parts["clear"].grab_focus(), look,
                  lambda: self.use("buttons"), look, lambda: seen.append(self.parts["choose"].is_focus()))
        self.assertEqual(seen, [
            ("Atalho no teclado", "CTRL + F9"), ("Atalho no controle", "SELECT + LB"),
            ("Atalho no teclado", "CTRL + F9"), ("Atalho no controle", "NENHUM"), True])

    def test_aberto_pelo_controle_mostra_os_botoes(self):
        self.use("buttons")
        seen = []
        self.edit(1, lambda: seen.append(self.parts["title"].get_text()))
        self.assertEqual(seen, ["Atalho no controle"])

    def test_o_proprio_atalho_pode_ser_escolhido_de_novo(self):
        self.edit(1, lambda: self.press_keys(CTRL, F9))
        self.assertIsNone(self.refusal)

    def test_depois_da_captura_o_iniciador_volta_a_receber_o_controle(self):
        seen = []
        self.edit(0, lambda: self.press_buttons(LB, RB),
                  lambda: seen.append((self.e.active_app_dialog.get_title(), len(read_layout(self.e.active_window())[0]))))
        self.assertEqual(seen[0][0], "Configurar iniciador")
        self.assertGreater(seen[0][1], 4)


class Recusar(Base):
    def refused(self, press, *codes):
        self.edit(0, lambda: press(*codes))
        self.assertEqual(self.shortcuts(0), ([], []))
        return self.refusal

    def test_teclas_do_atalho_global(self):
        self.assertIn("atalho global", self.refused(self.press_keys, F12))

    def test_tecla_do_global_com_modificadora_e_aceita(self):
        """O monitor confere antes o atalho do aplicativo, que é mais específico."""
        self.edit(0, lambda: self.press_keys(CTRL, F12))
        self.assertEqual(self.shortcuts(0)[0], [CTRL, F12])

    def test_teclas_de_outro_aplicativo_dizem_o_nome(self):
        self.assertIn("Filmes", self.refused(self.press_keys, CTRL, F9))

    def test_tecla_de_digitar_sozinha_ou_com_shift(self):
        self.assertIn("digitar", self.refused(self.press_keys, KEY_A))
        self.assertIn("digitar", self.refused(self.press_keys, SHIFT, KEY_A))

    def test_botoes_do_atalho_global_e_de_outro_aplicativo(self):
        self.assertIn("atalho global", self.refused(self.press_buttons, SELECT, START))
        self.assertIn("Filmes", self.refused(self.press_buttons, SELECT, LB))

    def test_um_botao_so_pede_dois_e_continua_esperando(self):
        self.assertIn("ao menos dois", self.refused(self.press_buttons, A))

    def test_atalho_do_sistema_so_avisa(self):
        self.e.system_shortcut_warning = lambda codes: "Ctrl+F5 já é do sistema." if codes == [CTRL, F5] else None
        seen = []
        self.edit(0, lambda: seen.append(self.parts["warning"].get_visible()), lambda: self.press_keys(CTRL, F5),
                  lambda: seen.append(self.parts["warning"].get_text()))
        self.assertFalse(seen[0])
        self.assertIn("já é do sistema", seen[1])
        self.assertEqual(self.shortcuts(0)[0], [CTRL, F5])


class AtalhoGlobalNoRemapear(Base):
    def setUp(self):
        super().setUp()
        self.dialog = self.e.build_remap_dialog("keyboard")
        gui_support.pump(100)

    def tearDown(self):
        self.dialog.destroy()
        super().tearDown()

    def commit(self):
        """Salva o rascunho fechando o aviso, se aparecer. Devolve (salvou, texto do aviso)."""
        texts = []

        def close():
            for window in Gtk.Window.list_toplevels():
                if isinstance(window, Gtk.MessageDialog) and window.get_visible():
                    texts.append(window.get_property("text"))
                    window.response(Gtk.ResponseType.OK)
            return False
        GLib.timeout_add(250, close)
        result = self.e.commit_remap_draft()
        gui_support.pump(300)
        return result, texts

    def test_teclas_de_um_aplicativo_sao_recusadas_na_hora(self):
        error = self.e.apply_global_hotkey_capture("F9", F9, {"ctrl": True, "alt": False, "shift": False, "meta": False})
        self.assertIn("Filmes", error)

    def test_combinacao_do_controle_de_um_aplicativo_nao_e_salva(self):
        self.e.pad_combo_draft = [SELECT, LB]
        saved, texts = self.commit()
        self.assertFalse(saved)
        self.assertIn("Filmes", texts[0])
        self.assertEqual(self.e.launcher_pad_combo, [])

    def test_sem_conflito_salva_sem_aviso(self):
        self.e.pad_combo_draft = [LB, RB]
        saved, texts = self.commit()
        self.assertIsNot(saved, False)
        self.assertEqual(texts, [])
        self.assertEqual(self.e.launcher_pad_combo, [LB, RB])


class Navegar(Base):
    def test_lados_andam_na_linha_e_cima_baixo_saem_dela(self):
        seen = []

        def go(direction):
            self.e.navigate_focus(direction)
            focus = self.e.active_window().get_focus()
            seen.append(next((name for name, widget in self.parts.items() if widget is focus), "fora"))
        self.edit(1, lambda: self.parts["choose"].grab_focus(), *(
            lambda d=d: go(d) for d in ("right", "right", "left", "down", "up", "up")), save=False)
        self.assertEqual(seen, ["clear", "clear", "choose", "fora", "choose", "fora"])
