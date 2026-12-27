"""Seção "Modo mouse" das configurações: combinação, velocidades e a função de cada botão."""
import json
import os
import shutil
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config  # noqa: E402
from devices.identity import ecodes  # noqa: E402
from input.mouse import (  # noqa: E402
    DEFAULT_ACTIONS, DEFAULT_RULES, ENTER, NOTHING, PLAY_PAUSE, Action, Rule, actions_from_json, rules_from_json)
from pad_support import AXES, FakePad  # noqa: E402
from devices.gamepad_reader import PadInput  # noqa: E402
from ui.config import devices_section, window as cg  # noqa: E402
from ui.config.app_shortcuts import MOUSE_COMBO  # noqa: E402
from ui.config.mouse_section import (  # noqa: E402
    ACTION_TYPE, FIXED_ACTIONS, KEY_ACTIONS, KEYS_TYPE, NEW_RULE, OTHER_KEYS, RULE_ACTIONS, SCRIPT_TYPE)
from ui.gtk import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = HOME / ".config" / "fastpad" / "config.json"
A, B, X, Y, LB, RB, HOME_BTN, SELECT, START = 304, 305, 307, 308, 310, 311, 316, 314, 315
LT, RT, DOWN, LEFT = 312, 313, 545, 546
CTRL, C, N = 29, 46, 49


class MouseSection(unittest.TestCase):
    def setUp(self):
        self.reopen(sample_config())

    def reopen(self, config=None):
        if config is not None:
            gui_support.write_config(HOME, config)
        self.e = editor = cg.Editor()
        self.addCleanup(lambda: editor.nav_stop.is_set() or editor.win.destroy())
        gui_support.wait_shown(self.e.win)

    @staticmethod
    def saved():
        return json.loads(CONFIG.read_text(encoding="utf-8"))

    def capture(self, *codes):
        """Segura e solta `codes`; devolve o aviso que ficou na captura, ou None se ela aceitou."""
        queue, seen = [(code, 1) for code in codes] + [(code, 0) for code in codes], []

        def step():
            if self.e.capture_dialog is None:
                return False
            if queue:
                code, value = queue.pop(0)
                self.e.handle_controller_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))
                return True
            seen.append(self.e.capture_progress.get_text())
            self.e.capture_dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(40, step)
        self.e._begin_button_capture(MOUSE_COMBO)
        return seen[0] if seen else None

    def test_combinacao_nova_e_gravada(self):
        self.assertEqual(self.e.mouse_combo_button.get_label(), "HOME + Y")
        self.assertIsNone(self.capture(HOME_BTN, RB))
        self.assertEqual(self.e.mouse_combo_button.get_label(), "HOME + RB")
        self.assertTrue(self.e.persist_changes())
        self.assertEqual(self.saved()["mouse_pad_combo"], [HOME_BTN, RB])

    def test_combinacao_sem_home_ou_que_se_confunde_e_recusada(self):
        self.assertIn("HOME", self.capture(RB, X))
        self.assertTrue(self.capture(HOME_BTN, SELECT), "é parte do atalho global")
        self.assertEqual(self.e.mouse_combo, [])
        config = sample_config()
        config["applications"][0]["shortcut_buttons"] = [HOME_BTN, X]
        self.e.win.destroy()
        self.reopen(config)
        self.assertIn(config["applications"][0]["name"], self.capture(HOME_BTN, X))

    def test_home_remapeado_vale_na_combinacao(self):
        self.e.button_mapping = {**self.e.button_mapping, "home": 704}
        self.assertIsNone(self.capture(704, X))
        self.assertEqual(self.e.mouse_combo, [HOME_BTN, X])

    def test_outros_atalhos_nao_tomam_a_combinacao(self):
        self.assertTrue(self.e.app_buttons_error([HOME_BTN, Y], []))
        self.assertIsNone(self.e.app_buttons_error([HOME_BTN, X], []))
        self.assertTrue(self.e.global_buttons_conflict(self.e.button_mapping, [HOME_BTN, Y]))

    def test_velocidades(self):
        for slider, direction in ((self.e.mouse_pointer_speed, "right"), (self.e.mouse_scroll_speed, "left")):
            self.e._focus(slider)
            for _ in range(2):
                self.e.navigate_focus(direction)
            self.assertIs(self.e.win.get_focus(), slider, "esquerda e direita mudam o valor, sem sair dele")
        self.e.persist_changes()
        self.assertEqual((self.saved()["mouse_pointer_speed"], self.saved()["mouse_scroll_speed"]), (150, 50))
        self.e.win.destroy()
        self.reopen({**sample_config(), "mouse_pointer_speed": 110})
        self.e.persist_changes()
        self.assertEqual(self.saved()["mouse_pointer_speed"], 110, "um valor fora dos passos não se perde")

    def test_funcoes_ficam_no_mapa_do_controle_em_uso(self):
        self.e.save_mouse_actions("pad", {A: Action("system", "maximize")})
        self.e.save_mouse_actions("", {B: Action("command", "~/x.sh")})
        data = self.saved()
        self.assertEqual(actions_from_json(data["mouse_profiles"]["pad"]), {A: Action("system", "maximize")})
        self.assertEqual(actions_from_json(data["mouse_actions"]), {B: Action("command", "~/x.sh")})
        self.e.persist_changes()
        self.assertEqual(self.saved()["mouse_profiles"], data["mouse_profiles"])
        self.e.device_fingerprint = "pad"
        dialog = self.e.build_mouse_buttons()
        self.addCleanup(dialog.destroy)
        self.assertEqual(dialog.actions, {A: Action("system", "maximize")})
        dialog.reset.clicked()
        self.assertEqual(dialog.actions, DEFAULT_ACTIONS)

    def choose(self, fill, code=A, answers=(Gtk.ResponseType.OK,)):
        """Abre a função de um botão, preenche com `fill(diálogo)` e responde; devolve o mapa que resultou."""
        parent = self.e.build_mouse_buttons()
        self.addCleanup(parent.destroy)
        queue = list(answers)

        def run(dialog):
            if len(queue) == len(answers):
                fill(dialog)
            return queue.pop(0)
        with mock.patch.object(cg.Gtk.Dialog, "run", run), \
                mock.patch("ui.config.mouse_section.MessageDialog") as message:
            self.e.choose_mouse_action(parent, code)
        self.warnings = message.call_count
        self.assertIsNone(self.e.mouse_keys_draft)
        return parent

    def test_escolher_comando_e_limpar_um_botao(self):
        def command(dialog):
            dialog.type.choose(SCRIPT_TYPE)
            self.assertTrue(dialog.command.get_mapped() and dialog.file_button.get_mapped())
            self.assertFalse(dialog.keys.get_mapped() or dialog.choice.get_mapped())
            dialog.command.set_text(" ~/meu script.sh ")
        parent = self.choose(command)
        self.assertEqual(parent.actions[A], Action("command", "~/meu script.sh"))
        self.assertEqual(parent.rows[A].get_child().get_text(), "~/meu script.sh")
        self.assertNotIn(313, self.choose(lambda dialog: dialog.choice.choose(0), code=313).actions)

    def test_combinacao_de_teclas(self):
        def keys(dialog):
            dialog.type.choose(KEYS_TYPE)
            self.assertFalse(dialog.keys_button.get_mapped(), "só com Outra combinação")
            dialog.keys.choose(OTHER_KEYS)
            self.assertTrue(dialog.keys_button.get_mapped())
            self.assertTrue(self.e.apply_mouse_keys_capture([CTRL]), "modificadora sozinha não serve")
            self.assertIsNone(self.e.apply_mouse_keys_capture([N, CTRL]))
        self.assertEqual(self.choose(keys).actions[A], Action("keys", (CTRL, N)), "o Ctrl é apertado antes")

    def test_captura_das_teclas_chega_ao_botao(self):
        shown = []

        def keys(dialog):
            dialog.type.choose(KEYS_TYPE)
            dialog.keys.choose(OTHER_KEYS)
            self.e.combo_capture = None
            message = Gtk.Label()
            for code in (CTRL, C):
                self.e._global_key_down(code, "", message)
            shown.append(dialog.keys_button.get_label())
        self.assertEqual(self.choose(keys).actions[A], Action("keys", (CTRL, C)))
        self.assertIn("CTRL", shown[0].upper())

    def test_sem_as_teclas_ou_o_comando_avisa_e_nao_fecha(self):
        for kind in (KEYS_TYPE, SCRIPT_TYPE):
            parent = self.choose(lambda dialog: dialog.type.choose(kind), DOWN,
                                 answers=(Gtk.ResponseType.OK, Gtk.ResponseType.CANCEL))
            self.assertEqual(self.warnings, 1)
            self.assertNotIn(DOWN, parent.actions)

    def test_funcao_de_midia_e_escolhida_pelo_nome(self):
        index = [action for action, _text in FIXED_ACTIONS].index(PLAY_PAUSE)
        parent = self.choose(lambda dialog: dialog.choice.choose(index), DOWN)
        self.assertEqual(parent.actions[DOWN], PLAY_PAUSE)
        dialog = self.e.build_mouse_action(parent, DOWN, PLAY_PAUSE)
        self.addCleanup(dialog.destroy)
        self.assertEqual(dialog.choice.get_active(), index, "reabre no nome, não como combinação de teclas")
        self.assertEqual(dialog.type.get_active(), ACTION_TYPE)

    def test_enter_e_escolhido_na_lista_de_teclas_e_e_o_inicial_de_a_e_y(self):
        def enter(dialog):
            dialog.type.choose(KEYS_TYPE)
            dialog.keys.choose([action for action, _text in KEY_ACTIONS].index(ENTER))
        parent = self.choose(enter, DOWN)
        self.assertEqual(parent.actions[DOWN], ENTER)
        self.assertEqual({parent.rows[code].get_child().get_text() for code in (DOWN, A, Y)}, {parent.rows[DOWN].get_child().get_text()})
        dialog = self.e.build_mouse_action(parent, DOWN, ENTER)
        self.addCleanup(dialog.destroy)
        self.assertEqual((dialog.type.get_active(), dialog.keys.get_active()), (KEYS_TYPE, 0))

    def pick(self, *steps, start="", answer=Gtk.ResponseType.OK):
        """Abre "Escolher arquivo" e segue `steps`: nomes de linhas a confirmar. Devolve o comando que ficou."""
        parent = self.e.build_mouse_buttons()
        self.addCleanup(parent.destroy)
        dialog = self.e.build_mouse_action(parent, A, Action("command", start) if start else None)
        self.addCleanup(dialog.destroy)
        dialog.type.choose(SCRIPT_TYPE)
        dialog.show_all()
        errors = []

        def act():
            picker = self.e.active_window()
            try:
                for name in steps:
                    row = [each[0] for each in picker.model].index(name)
                    picker.table.set_cursor(Gtk.TreePath.new_from_indices([row]))
                    self.e.dispatch_navigation("activate")
            except Exception as exc:      # dentro do laço do GTK a falha não chegaria ao teste
                errors.append(exc)
            if errors or picker.selected is None:
                picker.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(200, act)
        with mock.patch("ui.config.mouse_section.MessageDialog") as message:
            message.return_value.ask.return_value = answer
            dialog.file_button.clicked()
        self.warnings = message.call_count
        if errors:
            raise errors[0]
        return dialog.command.get_text()

    def scripts(self):
        folder = Path(tempfile.mkdtemp(dir=HOME))
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "meus scripts").mkdir()
        for name, mode in (("pronto.sh", 0o755), ("sem permissão.sh", 0o644)):
            script = folder / "meus scripts" / name
            script.write_text("true\n", encoding="utf-8")
            script.chmod(mode)
        return folder

    def test_script_e_escolhido_pelas_pastas(self):
        folder = self.scripts()
        command = self.pick(folder.name, "meus scripts", "pronto.sh")
        self.assertEqual((command, self.warnings), (f"'{folder}/meus scripts/pronto.sh'", 0))
        self.assertEqual(self.pick("pronto.sh", start=command), command, "reabre na pasta do arquivo atual")
        self.assertEqual(self.pick(start="ls -l"), "ls -l", "cancelar não muda o comando")

    def test_script_sem_permissao_so_e_usado_se_ela_for_dada(self):
        folder = self.scripts()
        script, steps = folder / "meus scripts/sem permissão.sh", (folder.name, "meus scripts", "sem permissão.sh")
        self.assertEqual(self.pick(*steps, answer=Gtk.ResponseType.CANCEL), "")
        self.assertFalse(os.access(script, os.X_OK))
        self.assertEqual(self.pick(*steps), f"'{script}'")
        self.assertTrue(os.access(script, os.X_OK))

    # --- por programa
    def rules_dialog(self):
        parent = self.e.build_mouse_buttons()
        self.addCleanup(parent.destroy)
        return parent

    def edit(self, rules, index, fill, answers=(Gtk.ResponseType.OK,)):
        queue = list(answers)

        def run(dialog):
            if len(queue) == len(answers):
                fill(dialog)
            return queue.pop(0)
        with mock.patch.object(cg.Gtk.Dialog, "run", run), \
                mock.patch("ui.config.mouse_section.open_programs", lambda: [("Code", "a.py"), ("vlc", "filme")]), \
                mock.patch("ui.config.mouse_section.MessageDialog") as message:
            self.e.edit_mouse_rule(rules, index)
        self.warnings = message.call_count

    def test_regra_nova_e_gravada_e_sobrevive_a_reabrir(self):
        rules = self.rules_dialog()

        def fill(dialog):
            dialog.program.choose(1)
            dialog.title_field.set_text(" filme ")
            self.e._set_mouse_actions(dialog, {B: NOTHING, X: PLAY_PAUSE})
            self.assertEqual(dialog.rows[A].get_child().get_text(), RULE_ACTIONS[0][1])
        self.edit(rules, NEW_RULE, fill)
        wanted = (*DEFAULT_RULES, Rule("vlc", "filme", {B: NOTHING, X: PLAY_PAUSE}))
        self.assertEqual(tuple(rules.rules), wanted)
        self.assertEqual([row[0] for row in rules.model], ["firefox", "vlc"])
        self.assertTrue(rules.model[0][2].startswith("LB + A: "))
        self.e.save_mouse_actions("", DEFAULT_ACTIONS, rules.rules)
        self.assertEqual(rules_from_json(self.saved()["mouse_rules"]), wanted)
        self.e.win.destroy()
        self.reopen()
        self.e.persist_changes()
        self.assertEqual(rules_from_json(self.saved()["mouse_rules"]), wanted)

    def test_editar_mantem_o_programa_fechado_e_remover_vale_ao_gravar(self):
        rules = self.rules_dialog()
        self.edit(rules, 0, lambda dialog: dialog.title_field.set_text("Vimeo"))
        self.assertEqual(rules.rules, [Rule("firefox", "Vimeo", {(LB, A): PLAY_PAUSE})])
        self.edit(rules, 0, lambda dialog: None, answers=(Gtk.ResponseType.REJECT,))
        self.assertEqual((rules.rules, len(rules.model)), ([], 0))
        self.e.save_mouse_actions("", DEFAULT_ACTIONS, rules.rules)
        self.assertEqual(self.saved()["mouse_rules"], [], "a regra inicial removida não volta")

    def test_regra_incompleta_ou_repetida_avisa_e_nao_fecha(self):
        rules = self.rules_dialog()
        rules.rules.append(Rule("vlc", "", {A: NOTHING}))

        def repeated(dialog):
            dialog.program.choose(1)
            self.e._set_mouse_actions(dialog, {A: PLAY_PAUSE})
        for fill in (lambda dialog: None, lambda dialog: dialog.program.choose(0), repeated):
            self.edit(rules, NEW_RULE, fill, answers=(Gtk.ResponseType.OK, Gtk.ResponseType.CANCEL))
            self.assertEqual(self.warnings, 1)
            self.assertEqual(len(rules.rules), 2)

    def test_funcao_de_um_botao_numa_regra(self):
        rules = self.rules_dialog()
        rule = self.e.build_mouse_rule(rules, Rule("firefox", "", {A: PLAY_PAUSE}))
        self.addCleanup(rule.destroy)
        for kind, index, expected in ((ACTION_TYPE, 1, {A: NOTHING}), (SCRIPT_TYPE, 0, {A: Action("command", "x.sh")}),
                                      (ACTION_TYPE, 0, {})):
            def run(dialog, kind=kind, index=index):
                dialog.type.choose(kind)
                dialog.choice.choose(index)
                dialog.command.set_text("x.sh")
                return Gtk.ResponseType.OK
            with mock.patch.object(cg.Gtk.Dialog, "run", run):
                self.e.choose_mouse_action(rule, A)
            self.assertEqual(rule.actions, expected)

    def test_combinacao_capturada_ganha_funcao_e_some_com_a_normal(self):
        rules = self.rules_dialog()
        rule = self.e.build_mouse_rule(rules)
        self.addCleanup(rule.destroy)
        for index, expected in ((1, {(RB, X): NOTHING}), (0, {})):
            def run(dialog, index=index):
                if dialog is self.e.capture_dialog:
                    for code in (HOME_BTN, X):
                        self.e._pad_capture_event(code, 1)
                    self.e._pad_capture_event(X, 0)
                    self.assertIn("HOME", self.e.capture_progress.get_text())
                    for code in (RB, X):
                        self.e._pad_capture_event(code, 1)
                    self.e._pad_capture_event(X, 0)
                else:
                    dialog.choice.choose(index)
                return Gtk.ResponseType.OK
            with mock.patch.object(cg.Gtk.Dialog, "run", run):
                rule.add_combo.clicked()
            self.assertEqual(rule.actions, expected)
            self.assertEqual((RB, X) in rule.rows, bool(expected))

    def capture_combo(self, *events):
        """Captura uma combinação com eventos crus do evdev, pelo leitor do configurador; devolve as funções da regra."""
        rule = self.e.build_mouse_rule(self.rules_dialog())
        self.addCleanup(rule.destroy)
        pad = FakePad(path=f"/dev/input/falso-{len(self.e.nav_reader._readers)}", axes=(*AXES, ecodes.ABS_Z, ecodes.ABS_RZ))
        pad.values[ecodes.ABS_Z] = pad.values[ecodes.ABS_RZ] = -32768
        with mock.patch("evdev.InputDevice", lambda _path: pad):
            self.e.nav_reader.open(pad.path)
        self.e.nav_reader._activate(pad.path)
        reader = self.e.nav_reader._readers[pad.path]

        def run(dialog):
            if dialog is self.e.capture_dialog:
                for kind, code, value in events:
                    pad.values[code] = value
                    reader._translate(types.SimpleNamespace(type=kind, code=code, value=value))
                    gui_support.pump(20)
            else:
                dialog.choice.choose(1)
            return Gtk.ResponseType.OK
        with mock.patch.object(cg.Gtk.Dialog, "run", run):
            rule.add_combo.clicked()
        return rule.actions

    def test_gatilho_e_direcional_por_eixo_entram_na_combinacao_do_programa(self):
        key, axis, full = ecodes.EV_KEY, ecodes.EV_ABS, 32767
        hat = ecodes.ABS_HAT0X
        self.assertEqual(self.capture_combo((axis, ecodes.ABS_Z, full), (key, A, 1), (key, A, 0)), {(LT, A): NOTHING})
        self.assertEqual(self.capture_combo((key, LB, 1), (axis, ecodes.ABS_RZ, full), (axis, ecodes.ABS_RZ, -32768)),
                         {(LB, RT): NOTHING})
        self.assertEqual(self.capture_combo((key, LB, 1), (axis, hat, -1), (axis, hat, 0)), {(LB, LEFT): NOTHING})
        self.assertEqual(self.capture_combo((axis, ecodes.ABS_HAT0Y, 1), (key, A, 1), (key, A, 0)), {(DOWN, A): NOTHING})

    def test_gatilho_por_eixo_nao_entra_nos_atalhos_globais(self):
        """O monitor, que os obedece, não lê o gatilho por eixo."""
        self.e.active_app_dialog, seen = None, []

        def run(dialog):
            for code, value in ((HOME_BTN, 1), (LT, 1), (LT, 0)):
                self.e.handle_controller_event(PadInput(ecodes.EV_KEY, code, value, 0.0, from_axis=code == LT))
                gui_support.pump(20)
            seen.append((set(self.e.pad_capture["held"]), list(self.e.pad_capture["peak"])))
            return Gtk.ResponseType.CANCEL
        with mock.patch.object(cg.Gtk.Dialog, "run", run):
            self.e._begin_button_capture(MOUSE_COMBO)
        self.assertEqual(seen, [({HOME_BTN}, [HOME_BTN])])

    def test_controle_conectado_com_a_janela_aberta(self):
        """A lista de controles atualiza o "Configurar iniciador" aberto; os outros diálogos não têm essa parte."""
        dialog = self.e.build_mouse_buttons()
        self.addCleanup(dialog.destroy)
        self.e.active_app_dialog = dialog
        self.e.refresh_app_dialog_devices()
        self.e.active_app_dialog = None


if __name__ == "__main__":
    unittest.main()
