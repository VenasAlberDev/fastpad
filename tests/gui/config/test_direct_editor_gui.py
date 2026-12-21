"""Editor direto (Y no Launcher, `--edit-app-index`): só o "Configurar iniciador" aparece, a janela de configurações
nunca é mostrada; salvar grava só aquele iniciador e fecha tudo, cancelar não grava nada.

Substitui (beta.13) as asserções de texto sobre `direct_edit_mode`, `self.win.hide()` e `open_initial_app_editor`
(test_source_config_layout.py e test_source_validate_inline.py)."""
import json
import threading
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from config import schema  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402
from i18n import _  # noqa: E402

cg.find_gamepad = lambda path=None: None
FOLDER = HOME / ".config" / "fastpad"
CONFIG = FOLDER / "config.json"
APPS = [{"name": "Um", "command": "/bin/true", "arguments": ""},
        {"name": "Dois", "command": "/bin/false", "arguments": "--x"}]


class DirectEditor(unittest.TestCase):
    def setUp(self):
        devices_section.scan_connected_gamepads = lambda: []
        for name in ("known_devices.json", "known_devices.lock"):
            (FOLDER / name).unlink(missing_ok=True)
        gui_support.write_config(HOME, schema.normalize({"config_version": 13, "applications": APPS}))
        self.before = CONFIG.read_bytes()
        self.seen = {}

    def run_editor(self, index, answer):
        """Abre o editor direto; quando o diálogo aparece, anota o estado e responde com `answer(dialog)`."""
        def when_shown():
            dialog = self.editor.active_app_dialog
            if dialog is None or not dialog.get_mapped():
                return GLib.SOURCE_CONTINUE
            self.seen.update(
                window_mapped=self.editor.win.get_mapped(),
                name=dialog.app_dialog_parts["fields"][0].get_text(),
                transient=dialog.get_transient_for())
            answer(dialog)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(50, when_shown)
        self.editor = cg.Editor(edit_app_index=index)
        destroyed = []
        self.editor.win.connect("destroy", lambda *_: destroyed.append(True))
        self.assertTrue(gui_support.pump_until(lambda: destroyed, 8000), "a janela fecha ao terminar a edição")

    def test_so_o_editor_do_iniciador_aparece_e_salvar_grava_e_fecha(self):
        def save(dialog):
            dialog.app_dialog_parts["fields"][0].set_text("Dois editado")
            dialog.response(Gtk.ResponseType.OK)
        self.run_editor(1, save)
        self.assertEqual(self.seen["name"], "Dois", "abre no iniciador pedido")
        self.assertFalse(self.seen["window_mapped"], "a janela de configurações não aparece atrás")
        self.assertIsNone(self.seen["transient"], "o diálogo não depende da janela escondida")
        apps = json.loads(CONFIG.read_text(encoding="utf-8"))["applications"]
        self.assertEqual([(a["name"], a["command"], a["arguments"]) for a in apps],
                         [("Um", "/bin/true", ""), ("Dois editado", "/bin/false", "--x")])

    def test_cancelar_nao_grava_e_fecha(self):
        self.run_editor(0, lambda dialog: dialog.response(Gtk.ResponseType.CANCEL))
        self.assertEqual(self.seen["name"], "Um")
        self.assertEqual(CONFIG.read_bytes(), self.before)

    def test_indice_inexistente_fecha_sem_abrir_nada(self):
        self.run_editor(7, lambda dialog: self.fail("nenhum diálogo deveria abrir"))
        self.assertEqual(self.seen, {})
        self.assertEqual(CONFIG.read_bytes(), self.before)

    def editor_rows_after_late_scan(self):
        """Abre o editor direto com a busca de controles terminando só depois de o diálogo estar montado; devolve as
        linhas (identificador, estado) da tabela de controles assim que o PAD1 aparecer como conectado."""
        dialog_open, states = threading.Event(), []

        def slow_scan():
            dialog_open.wait(3)                 # só responde com o diálogo já montado
            return [{"id": "serial:PAD1", "name": "Pad", "detail": "PAD1"}]
        devices_section.scan_connected_gamepads = slow_scan

        def answer(dialog):
            dialog_open.set()
            def check():
                rows = [(row[3], row[2]) for row in dialog.app_dialog_parts["device_store"]]
                if ("serial:PAD1", _("Connected")) not in rows:
                    return GLib.SOURCE_CONTINUE
                states.append(rows)
                dialog.response(Gtk.ResponseType.CANCEL)
                return GLib.SOURCE_REMOVE

            def give_up():
                if not states:
                    dialog.response(Gtk.ResponseType.CANCEL)
                return GLib.SOURCE_REMOVE
            GLib.timeout_add(20, check)
            GLib.timeout_add(3000, give_up)
        self.run_editor(0, answer)
        self.assertTrue(states, "o controle conectado aparece como conectado no editor")
        return states[0]

    def test_controle_conhecido_e_conectado_aparece_conectado_mesmo_com_a_busca_terminando_depois(self):
        """Teste da beta.13: o 8BitDo conectado aparecia "Desconectado" no editor aberto pelo Y. A busca roda numa thread
        e terminava depois de o diálogo montar a tabela; o resultado não chegava a ela."""
        from devices import catalog
        catalog.record_devices([{"id": "serial:PAD1", "name": "Pad"}])
        self.assertEqual(self.editor_rows_after_late_scan(), [("serial:PAD1", _("Connected"))],
                         "a linha que já existia muda de estado, sem duplicar")

    def test_controle_novo_conectado_entra_na_tabela_do_editor_aberto(self):
        self.assertEqual(self.editor_rows_after_late_scan(), [("serial:PAD1", _("Connected"))],
                         "a linha de nenhum controle conhecido dá lugar ao controle")
