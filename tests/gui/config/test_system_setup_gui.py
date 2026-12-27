"""Preparar o sistema: a janela, e os recursos apagados com o motivo. A instalação é falsa: nada pede senha."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import app_info  # noqa: E402
import setup_support  # noqa: E402
from bluetooth_support import FakeBluetoothTransport, isolated_service  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from devices.bluetooth.transport import TransportError  # noqa: E402
from system import system_setup  # noqa: E402
from system.system_setup import BLUETOOTH, FIX, ITEMS, KEYBOARD, LOGIN, MISSING, OUTDATED, READY, SHORTCUT  # noqa: E402
from system.system_setup import Outcome, State  # noqa: E402
from ui.common.setup_dialog import SetupDialog  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config.onscreen_keyboard import OnScreenKeyboard  # noqa: E402
from ui.gtk import Gdk, GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
APPLY, CLOSE = Gtk.ResponseType.APPLY, Gtk.ResponseType.CLOSE


class Janela(unittest.TestCase):
    def setUp(self):
        self.items, self.manager, self.undo = dict.fromkeys(ITEMS, MISSING), "apt", False
        self.asked, self.outcome = [], Outcome("done")

    def open(self, selected=None):
        def run(action, items):
            self.asked.append((action, list(items)))
            if self.outcome.kind == "done":
                self.items.update(dict.fromkeys(items, READY))
            return self.outcome
        dialog = SetupDialog(None, selected, run=run,
                             read_state=lambda: State(dict(self.items), self.manager, self.undo))
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        gui_support.wait_shown(dialog)
        return dialog

    def install(self, dialog):
        dialog.install_button.clicked()
        self.assertTrue(gui_support.pump_until(lambda: not dialog.busy))

    def test_marca_o_que_falta_menos_a_correcao_que_muda_a_seguranca(self):
        self.items[BLUETOOTH] = READY
        dialog = self.open()
        self.assertEqual(dialog.chosen(), [KEYBOARD, SHORTCUT])
        self.assertFalse(dialog.checks[BLUETOOTH].get_sensitive())
        self.assertIn("todos os programas", dialog.notes[SHORTCUT].get_text())      # o aviso vem antes da senha

    def test_correcao_de_outra_versao_vem_marcada(self):
        self.items[FIX] = OUTDATED
        self.assertIn(FIX, self.open().chosen())

    def test_instala_so_o_marcado_e_continua_aberta(self):
        dialog = self.open()
        dialog.checks[KEYBOARD].set_active(False)
        self.install(dialog)
        self.assertEqual(self.asked, [("install", [BLUETOOTH, SHORTCUT])])
        self.assertTrue(dialog.get_visible())
        self.assertFalse(dialog.checks[BLUETOOTH].get_sensitive())
        self.assertFalse(dialog.checks[KEYBOARD].get_active(), "o que foi recusado não volta marcado")
        self.assertFalse(dialog.fallback.get_visible())

    def test_nada_marcado_nao_instala(self):
        dialog = self.open(selected=())
        self.assertFalse(dialog.install_button.get_sensitive())
        dialog.checks[KEYBOARD].set_active(True)
        self.assertTrue(dialog.install_button.get_sensitive())

    def test_senha_cancelada_mantem_a_escolha_sem_oferecer_o_terminal(self):
        self.outcome = Outcome("cancelled")
        dialog = self.open(selected=(SHORTCUT,))
        self.install(dialog)
        self.assertEqual(dialog.chosen(), [SHORTCUT])
        self.assertIn("Nada foi mudado", dialog.status_label.get_text())
        self.assertFalse(dialog.fallback.get_visible())

    def test_falha_mostra_o_motivo_e_copia_o_comando_do_que_falhou(self):
        self.outcome = Outcome("failed", (KEYBOARD,), "E: pacote não encontrado")
        dialog = self.open()
        self.install(dialog)
        self.assertIn("E: pacote não encontrado", dialog.status_label.get_text())
        self.assertTrue(dialog.fallback.get_visible())
        dialog.copy_button.clicked()
        copied = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
        self.assertTrue(copied.endswith("--prepare virtual-keyboard"), copied)

    def test_janela_de_senha_que_nao_abre_oferece_o_terminal(self):
        self.outcome = Outcome("no-password")
        dialog = self.open(selected=(SHORTCUT,))
        self.install(dialog)
        self.assertTrue(dialog.command_label.get_text().endswith("--prepare global-shortcut"))
        self.assertTrue(dialog.fallback.get_visible())

    def test_erro_inesperado_nao_prende_a_janela(self):
        dialog = self.open()
        dialog._run = mock.Mock(side_effect=RuntimeError("quebrou"))
        with self.assertLogs("fastpad.setup", "ERROR"):
            self.install(dialog)
        self.assertIn("quebrou", dialog.status_label.get_text())

    def test_nao_fecha_no_meio_e_fecha_depois(self):
        dialog, answers = self.open(), []
        dialog.connect("response", lambda _dialog, response: answers.append(response))
        dialog.busy = True
        dialog.response(CLOSE)
        self.assertEqual(answers, [])
        dialog.busy = False
        dialog.response(CLOSE)
        self.assertEqual(answers, [CLOSE])

    def test_alt_f4_no_meio_nao_fecha(self):
        dialog, seen = self.open(), []
        dialog.busy = True

        def close(last):
            seen.append(dialog.get_visible() and not answered)
            dialog.busy = not last
            dialog.close()          # o mesmo `delete-event` do gerenciador de janelas
            return False
        answered = []
        GLib.timeout_add(100, close, False)
        GLib.timeout_add(500, close, True)
        answered.append(dialog.run())
        self.assertEqual(seen, [True, True])

    def test_aviso_de_reiniciar_aparece_com_o_sucesso(self):
        self.undo = True
        self.outcome = Outcome("done", warnings=(system_setup.RESTART_ADAPTER,))
        dialog = self.open()
        dialog.undo_button.clicked()
        self.assertTrue(gui_support.pump_until(lambda: not dialog.busy))
        self.assertIn("Reinicie o computador", dialog.status_label.get_text())

    def test_sem_gerenciador_diz_o_que_instalar(self):
        self.manager = None
        dialog = self.open()
        self.assertEqual(dialog.chosen(), [SHORTCUT])
        self.assertIn("onboard", dialog.notes[KEYBOARD].get_text())

    def test_desfazer_so_aparece_quando_ha_o_que_desfazer(self):
        self.assertFalse(self.open().undo_button.get_visible())
        self.undo = True
        dialog = self.open()
        dialog.undo_button.clicked()
        self.assertTrue(gui_support.pump_until(lambda: not dialog.busy))
        self.assertEqual(self.asked, [("undo", [])])

    def start_over(self):
        with mock.patch.object(app_info, "APP_VERSION", "1.3.0~appimage.1.abc1234"):
            dialog = self.open()
        self.assertTrue(dialog.start_over_button.get_visible())
        system_setup.mark_offered()
        self.addCleanup(system_setup.forget_offered)
        dialog.start_over_button.clicked()
        self.assertTrue(gui_support.pump_until(lambda: not dialog.busy))
        return system_setup._offered_mark().exists()

    def test_recomecar_so_existe_em_desenvolvimento(self):
        with mock.patch.object(app_info, "APP_VERSION", "1.2.0"):
            self.assertFalse(self.open().start_over_button.get_visible())

    def test_recomecar_desfaz_e_volta_a_ser_a_primeira_vez(self):
        self.undo = True
        self.assertFalse(self.start_over())
        self.assertEqual(self.asked, [("undo", [])])

    def test_recomecar_sem_nada_a_desfazer_nao_pede_a_senha(self):
        self.assertFalse(self.start_over())
        self.assertEqual(self.asked, [])

    def test_recomecar_cancelado_nao_esquece_a_oferta(self):
        self.undo, self.outcome = True, Outcome("cancelled")
        self.assertTrue(self.start_over())


class Telas(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.system = setup_support.bare_system(self.folder / "raiz")
        patched = mock.patch.dict(os.environ, FASTPAD_SYSTEM_ROOT=str(self.system))
        patched.start()
        self.addCleanup(patched.stop)
        self.addCleanup(lambda: system_setup._offered_mark().unlink(missing_ok=True))     # cada teste é a primeira vez
        write_config(sample_config())

    def editor(self, **options):
        editor = cg.Editor(**options)
        self.addCleanup(lambda: editor.nav_stop.is_set() or editor.win.destroy())
        gui_support.pump(100)
        return editor

    def prepare(self):
        setup_support.prepared_system(self.system)

    def test_atalho_global_do_teclado_apagado_ate_haver_a_permissao(self):
        editor = self.editor()
        self.assertFalse(editor.launcher_hotkey_button.get_sensitive())
        self.assertTrue(editor.shortcut_notice.get_visible())
        editor.keyboard_mouse_active = False            # com o controle, o botão mostra o atalho dele
        editor.update_button_action_labels()
        self.assertTrue(editor.launcher_hotkey_button.get_sensitive())
        self.assertFalse(editor.shortcut_notice.get_visible())
        editor.keyboard_mouse_active = True
        self.prepare()
        editor.refresh_setup_state()
        self.assertTrue(editor.launcher_hotkey_button.get_sensitive())
        self.assertFalse(editor.shortcut_notice.get_visible())

    def test_remapear_e_iniciador_dizem_o_que_falta(self):
        editor = self.editor()
        remap = editor.build_remap_dialog("keyboard")
        self.addCleanup(remap.destroy)
        button = editor.keyboard_capture_buttons["launcher"] if "launcher" in editor.keyboard_capture_buttons \
            else list(editor.keyboard_capture_buttons.values())[-1]
        self.assertFalse(button.get_sensitive())
        self.assertTrue(editor.remap_shortcut_notice.get_visible())
        app = editor.build_app_dialog(("App", "app", ""), {"shortcut_keys": [59]})
        self.addCleanup(app.destroy)
        parts = app.app_dialog_parts["shortcuts"]["parts"]
        self.assertFalse(parts["choose"].get_sensitive())
        self.assertTrue(parts["clear"].get_sensitive(), "um atalho antigo ainda pode ser retirado")

    def test_instalar_abre_a_janela_com_so_aquele_item(self):
        editor, seen = self.editor(), []

        def run(dialog):
            seen.append(dialog.chosen())
            self.prepare()
            return CLOSE
        with mock.patch.object(SetupDialog, "run", run):
            editor.shortcut_notice.button.clicked()
            editor.system_setup_button.clicked()
        self.assertEqual(seen, [[SHORTCUT], []])
        self.assertTrue(editor.launcher_hotkey_button.get_sensitive(), "a tela se atualiza ao fechar")

    def test_bluetooth_sem_bluez_e_depois_de_instalado(self):
        editor = self.editor()
        transport = FakeBluetoothTransport()
        service = isolated_service(transport, self.folder)
        works, transport.start = transport.start, mock.Mock(side_effect=TransportError("org.bluez.Error", "ausente"))
        dialog = editor.build_bluetooth_dialog(service)
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        self.assertTrue(dialog.bluez_notice.get_visible())
        self.assertFalse(dialog.ssp_notice.get_visible())
        for widget in (dialog.power_check, dialog.scan_button, dialog.table, dialog.connect_button, dialog.ssp_switch):
            self.assertFalse(widget.get_sensitive())

        transport.start = works
        with mock.patch.object(SetupDialog, "run", lambda _dialog: self.prepare()):
            dialog.bluez_notice.button.clicked()
        self.assertFalse(dialog.bluez_notice.get_visible())
        self.assertTrue(dialog.scan_button.get_sensitive() and dialog.ssp_switch.get_sensitive())
        self.assertTrue(service.snapshot.available, "o serviço volta a tentar")
        self.assertNotIn("indisponível", dialog.status_label.get_text(), "a frase de antes sai")

    def test_correcao_ligada_por_outra_versao_ainda_se_desliga(self):
        service = isolated_service(FakeBluetoothTransport(), self.folder)
        dialog = self.editor().build_bluetooth_dialog(service)
        self.addCleanup(dialog.destroy)
        dialog._setup_reason = lambda item: "de outra versão" if item == FIX else None
        for enabled in (True, False):
            service._ssp_workaround_enabled = enabled
            service._rebuild_and_emit()
            gui_support.pump(50)
            self.assertEqual(dialog.ssp_switch.get_sensitive(), enabled)

    def test_correcao_sem_o_servico_so_apaga_a_chave_dela(self):
        self.prepare()
        (self.system / "etc/systemd/system/fastpad-bt-ssp.service").unlink()
        dialog = self.editor().build_bluetooth_dialog(isolated_service(FakeBluetoothTransport(), self.folder))
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        self.assertTrue(dialog.ssp_notice.get_visible() and dialog.scan_button.get_sensitive())
        self.assertFalse(dialog.ssp_switch.get_sensitive())

    def test_teclado_proprio_continua_e_oferece_o_do_sistema(self):
        editor, seen = self.editor(), []

        def run(keyboard):
            notices = [child for child in keyboard.get_content_area().get_children()
                       if type(child).__name__ == "SetupNotice" and child.get_visible()]
            seen.append((len(notices), keyboard.key_rows[0][0].get_sensitive()))
            return Gtk.ResponseType.CANCEL
        with mock.patch.object(OnScreenKeyboard, "run", run), \
                mock.patch.object(cg.OnScreenKeyboardMixin, "_open_system_keyboard", return_value=False):
            editor.open_virtual_keyboard(Gtk.Entry(), editor.win)
            editor.keyboard_mouse_active = False
            editor.open_virtual_keyboard(Gtk.Entry(), editor.win)
        self.assertEqual(seen, [(1, True), (0, True)])

    def test_appimage_abre_a_janela_so_na_primeira_vez(self):
        opened = []
        with mock.patch.dict(os.environ, APPDIR="/tmp/.mount_x"), \
                mock.patch.object(SetupDialog, "run", lambda dialog: opened.append(dialog.chosen())):
            self.editor()
            self.assertTrue(gui_support.pump_until(lambda: opened))
            self.editor()
        self.assertEqual(opened, [[BLUETOOTH, KEYBOARD, SHORTCUT]])
        self.assertTrue((HOME / ".local/state/fastpad/setup-offered").exists())

    def test_aberta_direto_vem_sem_as_configuracoes_atras_e_conta_como_oferecida(self):
        seen = {}

        def run(dialog):
            seen.update(chosen=dialog.chosen(), parent=dialog.get_transient_for(), behind=editors[0].win.get_mapped())
            return CLOSE
        editors, destroyed = [], []
        with mock.patch.dict(os.environ, APPDIR="/tmp/.mount_x"), mock.patch.object(SetupDialog, "run", run):
            editors.append(cg.Editor(open_setup=True))
            editors[0].win.connect("destroy", lambda *_: destroyed.append(True))
            self.assertTrue(gui_support.pump_until(lambda: destroyed, 8000))
            self.assertFalse(system_setup.should_offer())
        self.assertEqual(seen, {"chosen": [BLUETOOTH, KEYBOARD, SHORTCUT], "parent": None, "behind": False})


if __name__ == "__main__":
    unittest.main()