"""B (ou Esc) numa janela com Cancelar e Salvar: com mudança por salvar, pergunta antes de descartar."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config, write_config  # noqa: E402
from input.mouse import MIDDLE_CLICK, Action  # noqa: E402
from ui.components.dialog import MessageDialog  # noqa: E402
from ui.config import devices_section, window as cg  # noqa: E402
from ui.gtk import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
KEEP, DISCARD, SAVE = Gtk.ResponseType.CANCEL, Gtk.ResponseType.REJECT, Gtk.ResponseType.OK


class BackWithChanges(unittest.TestCase):
    def setUp(self):
        write_config(sample_config())
        self.editor = cg.Editor()
        self.addCleanup(self.editor.win.destroy)
        gui_support.wait_shown(self.editor.win)
        self.questions = 0

    def drive(self, change, *answers):
        """Com a próxima janela aberta: `change(janela)`, B, e cada resposta à pergunta (B de novo após "Continuar")."""
        answers, state = list(answers), {"dialog": None}

        def step():
            window = self.editor.active_window()
            if window is self.editor.win:
                return state["dialog"] is None
            if isinstance(window, MessageDialog):
                self.questions += 1
                window.response(answers.pop(0))
                return True
            if state["dialog"] is None:
                state["dialog"] = window
                change(window)
            GLib.idle_add(self.editor.dispatch_navigation, "back")
            return True
        GLib.timeout_add(80, step)

    def edit_app(self, change, *answers, **options):
        self.drive(change, *answers)
        return self.editor.app_dialog(("App", "/bin/true", ""), {"other_shortcuts": []}, **options)

    @staticmethod
    def rename(dialog):
        dialog.app_dialog_parts["fields"][0].set_text("Novo")

    @staticmethod
    def set_shortcut(dialog):
        dialog.app_dialog_parts["shortcuts"]["buttons"] = [316, 304]

    def test_programa_removido_conta_como_mudanca_dos_botoes(self):
        parent = self.editor.build_mouse_buttons()
        self.addCleanup(parent.destroy)
        self.assertFalse(parent.unsaved())
        self.editor._set_mouse_rules(parent, [])
        self.assertTrue(parent.unsaved())

    def edit_rule(self, change, *answers):
        parent = self.editor.build_mouse_buttons()
        self.addCleanup(parent.destroy)
        self.drive(change, *answers)
        self.editor.edit_mouse_rule(parent, 0)
        return parent.rules[0].title

    def test_programa_sem_mudanca_fecha_sem_perguntar(self):
        self.assertEqual(self.edit_rule(lambda _dialog: None), "YouTube")
        self.assertEqual(self.questions, 0)

    def test_programa_com_mudanca_pergunta(self):
        self.assertEqual(self.edit_rule(lambda dialog: dialog.title_field.set_text("Vimeo"), SAVE), "Vimeo")
        self.assertEqual(self.questions, 1)

    def test_sem_mudanca_fecha_sem_perguntar(self):
        self.assertIsNone(self.edit_app(lambda _dialog: None))
        self.assertEqual(self.questions, 0)

    def test_atalho_mudado_e_salvo_pela_pergunta(self):
        self.assertEqual(self.edit_app(self.set_shortcut, SAVE)["shortcut_buttons"], [316, 304])
        self.assertEqual(self.questions, 1)

    def test_reaberta_com_o_que_nao_foi_gravado_pergunta_mesmo_sem_mudanca_nova(self):
        self.assertEqual(self.edit_app(lambda _dialog: None, SAVE, unsaved=True)["name"], "App")
        self.assertEqual(self.questions, 1)

    def test_salvar_sem_comando_avisa_e_mantem_a_janela(self):
        def clear_command(dialog):
            self.rename(dialog)
            dialog.app_dialog_parts["fields"][1].set_text("")
        # Salvar, o aviso do que falta (OK) e, de volta à janela, Descartar.
        self.assertIsNone(self.edit_app(clear_command, SAVE, SAVE, DISCARD))
        self.assertEqual(self.questions, 3)

    def test_descartar_fecha_sem_salvar(self):
        self.assertIsNone(self.edit_app(self.rename, DISCARD))
        self.assertEqual(self.questions, 1)

    def test_continuar_editando_mantem_a_janela_e_o_que_foi_digitado(self):
        self.assertEqual(self.edit_app(self.rename, KEEP, SAVE)["name"], "Novo")
        self.assertEqual(self.questions, 2)

    def test_cancelar_descarta_sem_perguntar(self):
        def rename_and_cancel(dialog):
            self.rename(dialog)
            dialog.response(Gtk.ResponseType.CANCEL)
        self.assertIsNone(self.edit_app(rename_and_cancel))
        self.assertEqual(self.questions, 0)

    def test_remapear(self):
        before = dict(self.editor.button_mapping)
        self.drive(lambda _dialog: self.editor.remap_draft.update(confirm=before["back"], back=before["confirm"]), SAVE)
        self.editor.open_remap_dialog()
        self.assertEqual(self.questions, 1)
        self.assertEqual(self.editor.button_mapping["confirm"], before["back"])

    def test_remapear_sem_mudanca(self):
        self.drive(lambda _dialog: None)
        self.editor.open_remap_dialog()
        self.assertEqual(self.questions, 0)

    def test_botoes_do_modo_mouse(self):
        self.drive(lambda dialog: self.editor._set_mouse_actions(dialog, {304: Action("command", "ls")}), SAVE)
        self.editor.open_mouse_buttons()
        self.assertEqual(self.questions, 1)
        self.assertEqual(self.editor.data["mouse_actions"], {"304": {"kind": "command", "value": "ls"}})

    def test_funcao_de_um_botao_do_modo_mouse(self):
        parent = self.editor.build_mouse_buttons()
        self.addCleanup(parent.destroy)
        self.drive(lambda dialog: dialog.choice.set_active(3), SAVE)
        self.editor.choose_mouse_action(parent, 304)
        self.assertEqual(self.questions, 1)
        self.assertEqual(parent.actions[304], Action("button", MIDDLE_CLICK))


if __name__ == "__main__":
    unittest.main()
