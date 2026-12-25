"""1.0.0-beta.3: o configurador usa o store. Abrir não grava; salvar grava só o que mudou nesta
janela, sem desfazer o que outro processo salvou; arquivo corrompido ganha cópia."""
import json
import os
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from config import schema  # noqa: E402
from config.store import ConfigStore  # noqa: E402

cg.find_gamepad = lambda path=None: None
FOLDER = HOME / ".config" / "fastpad"
CONFIG = FOLDER / "config.json"
CORRUPT = '{"config_version": 11, "applications": [{"name": "A", "comm'
OLD = 1_000_000_000
APPS = [{"name": "Um", "command": "/bin/true", "arguments": ""},
        {"name": "Dois", "command": "/bin/false", "arguments": ""}]
BASE = schema.normalize({"config_version": 12, "applications": APPS, "debug_logging": False,
                         "autolaunch_devices": [{"id": "serial:A", "name": "Pad A"}],
                         "button_mappings": {"serial:A": {"confirm": 305, "back": 304}}})


def stored():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


class EditorBase(unittest.TestCase):
    def setUp(self):
        FOLDER.mkdir(parents=True, exist_ok=True)
        for path in FOLDER.iterdir():
            path.unlink()
        devices_section.scan_connected_gamepads = lambda: []
        self.editors = []
        self.addCleanup(self.close)

    def close(self):
        FOLDER.chmod(0o755)
        for editor in self.editors:
            editor.win.destroy()
        gui_support.pump(50)

    def open(self, data=None):
        if data is not None:
            gui_support.write_config(HOME, data)
        editor = cg.Editor()
        self.editors.append(editor)
        gui_support.pump(50)
        return editor


class AbrirESalvar(EditorBase):
    def test_abrir_sem_arquivo_nao_cria_e_salvar_cria(self):
        editor = self.open()
        self.assertFalse(CONFIG.exists())
        self.assertTrue(editor.persist_changes())
        self.assertEqual(stored(), schema.defaults())

    def test_primeira_gravacao_no_formato_novo_guarda_o_arquivo_antigo(self):
        raw = json.loads((gui_support.SRC.parent / "tests/data/config_0132_anon.json").read_text(encoding="utf-8"))
        editor = self.open(raw)
        before = CONFIG.read_bytes()
        backup = FOLDER / "config.json.pre-1.0"
        self.assertFalse(backup.exists(), "abrir não grava")
        editor.confirm.set_active(not editor.confirm.get_active())
        self.assertTrue(editor.persist_changes())
        self.assertEqual(backup.read_bytes(), before)
        self.assertEqual(stored(), {**schema.normalize(raw), "confirm_before_launch": not raw["confirm_before_launch"]})

    def test_editar_um_aplicativo_mantem_o_que_outra_versao_gravou_nele(self):
        editor = self.open({**BASE, "applications": [{**APPS[0], "futuro": 7}, APPS[1]]})
        editor._apply_app_dialog_values(0, {
            **schema.normalize({"applications": [APPS[0]]})["applications"][0], "name": "Outro nome"})
        self.assertTrue(editor.persist_changes())
        saved = stored()["applications"]
        self.assertEqual((saved[0]["name"], saved[0]["futuro"]), ("Outro nome", 7))
        self.assertNotIn("futuro", saved[1])

    def test_salvar_sem_mudanca_nao_regrava(self):
        editor = self.open(BASE)
        os.utime(CONFIG, (OLD, OLD))
        self.assertTrue(editor.persist_changes())
        self.assertEqual(CONFIG.stat().st_mtime, OLD)

    def test_corrompido_nao_e_tocado_ao_abrir_e_ganha_copia_ao_salvar(self):
        CONFIG.write_text(CORRUPT, encoding="utf-8")
        editor = self.open()
        self.assertEqual(CONFIG.read_text(encoding="utf-8"), CORRUPT)
        self.assertTrue(editor.persist_changes())
        self.assertEqual((FOLDER / "config.json.corrupt").read_text(encoding="utf-8"), CORRUPT)
        self.assertEqual(stored(), schema.defaults())


class SemAplicativos(EditorBase):
    """Quem instala do zero começa com a lista vazia."""

    def test_janela_avisa_e_sair_fecha(self):
        editor = self.open()
        self.assertEqual(len(editor.store), 0)
        self.assertIn("Nenhum aplicativo configurado", editor.status.get_text())
        self.assertEqual(editor.hotkey_text(editor.current_hotkey()), "TECLA NITRO")
        closed = []
        editor.win.connect("destroy", lambda *_: closed.append(True))
        editor.exit_editor()        # antes: "Adicione pelo menos um aplicativo" e a janela ficava
        self.assertEqual(closed, [True])
        self.assertEqual((stored()["applications"], stored()["default_application"]), ([], ""))

    def test_remover_todos_continua_vazio_ao_reabrir(self):
        editor = self.open(BASE)
        editor.selected_index = lambda: 0
        editor.remove_app()
        editor.remove_app()
        self.assertTrue(editor.persist_changes())
        self.assertEqual(len(self.open().store), 0)

    def test_remapear_sem_aplicativos_salva(self):
        editor = self.open()
        editor.remap_draft = dict(schema.DEFAULT_BUTTON_MAPPING, confirm=305, back=304)
        editor.keyboard_draft = dict(editor.keyboard_mapping)
        editor.pad_combo_draft = []
        self.assertTrue(editor.commit_remap_draft())
        self.assertEqual(stored()["button_mapping"]["confirm"], 305)


class MudancasDeOutroProcesso(EditorBase):
    def outside(self, **changes):
        ConfigStore().update(lambda data: data.update(changes))

    def test_salvar_preserva_o_que_outro_processo_mudou(self):
        editor = self.open(BASE)
        self.outside(confirm_before_launch=False, futura={"x": 1})
        editor.kill_children.set_active(False)
        self.assertTrue(editor.persist_changes())
        data = stored()
        self.assertFalse(data["kill_child_processes"], "a mudança desta janela")
        self.assertFalse(data["confirm_before_launch"], "a mudança do Launcher foi desfeita")
        self.assertEqual(data["futura"], {"x": 1})
        # salvar de novo não ressuscita o valor antigo que a janela ainda mostra
        editor.any.set_active(not editor.any.get_active())
        self.assertTrue(editor.persist_changes())
        self.assertFalse(stored()["confirm_before_launch"])
        self.assertFalse(stored()["kill_child_processes"])

    def test_mudar_aqui_vence_para_a_mesma_opcao(self):
        editor = self.open(BASE)
        self.outside(any_controller=False)
        editor.confirm.set_active(False)
        editor.any.set_active(False)
        self.assertTrue(editor.persist_changes())
        self.assertFalse(stored()["confirm_before_launch"])

    def test_remover_o_iniciador_padrao_grava_o_novo_padrao(self):
        editor = self.open(BASE)
        editor.selected_index = lambda: 0
        editor.remove_app()
        self.assertTrue(editor.persist_changes())
        self.assertEqual(stored()["default_application"], "Dois")
        self.assertEqual([app["name"] for app in stored()["applications"]], ["Dois"])

    def test_esquecer_controle_preserva_o_que_outro_processo_mudou(self):
        editor = self.open(BASE)
        self.outside(confirm_before_launch=False)
        editor.forget_device("serial:A", "Pad A")
        data = stored()
        self.assertEqual((data["autolaunch_devices"], data["button_mappings"]), ([], {}))
        self.assertFalse(data["confirm_before_launch"])


class ArquivoPerdidoComAJanelaAberta(EditorBase):
    """Só a mudança sobre os padrões apagaria o que a janela ainda mostra."""

    def check(self, break_file):
        editor = self.open({**BASE, "futura": {"x": 1}})
        editor.any.set_active(False)
        self.assertTrue(editor.persist_changes())
        break_file()
        editor.confirm.set_active(False)
        self.assertTrue(editor.persist_changes())
        self.assertEqual(stored(), {**BASE, "futura": {"x": 1}, "any_controller": False,
                                    "confirm_before_launch": False})

    def test_apagado(self):
        self.check(CONFIG.unlink)

    def test_corrompido(self):
        self.check(lambda: CONFIG.write_text(CORRUPT, encoding="utf-8"))
        self.assertEqual((FOLDER / "config.json.corrupt").read_text(encoding="utf-8"), CORRUPT)

    def test_esquecer_controle(self):
        editor = self.open(BASE)
        CONFIG.unlink()
        editor.forget_device("serial:A", "Pad A")
        self.assertEqual([app["name"] for app in stored()["applications"]], ["Um", "Dois"])
        self.assertEqual(stored()["button_mappings"], {})


class NaoConsegueGravar(EditorBase):
    def test_avisa_continua_aberto_e_sair_de_novo_fecha_sem_salvar(self):
        editor = self.open(BASE)
        before = CONFIG.read_bytes()
        closed = []
        editor.win.connect("destroy", lambda *_: closed.append(True))
        editor.confirm.set_active(False)
        FOLDER.chmod(0o555)
        self.assertFalse(editor.persist_changes())
        self.assertIn("Não foi possível salvar", editor.status.get_text())
        editor.exit_editor()
        self.assertEqual(closed, [], "a primeira tentativa avisa em vez de perder a mudança em silêncio")
        self.assertIn("Sair de novo", editor.status.get_text())
        editor.exit_editor()
        self.assertEqual(closed, [True], "a janela não pode prender o usuário")
        self.assertEqual(CONFIG.read_bytes(), before)

    def test_esquecer_controle_sem_conseguir_gravar_e_repetido_ao_salvar(self):
        editor = self.open(BASE)
        FOLDER.chmod(0o555)
        editor.forget_device("serial:A", "Pad A")
        self.assertIn("Não foi possível salvar", editor.status.get_text())
        FOLDER.chmod(0o755)
        self.assertIn("serial:A", stored()["button_mappings"])
        self.assertTrue(editor.persist_changes())
        self.assertEqual((stored()["autolaunch_devices"], stored()["button_mappings"]), ([], {}))

    def test_mudar_algo_depois_do_aviso_pede_confirmacao_de_novo(self):
        editor = self.open(BASE)
        closed = []
        editor.win.connect("destroy", lambda *_: closed.append(True))
        FOLDER.chmod(0o555)
        editor.confirm.set_active(False)
        editor.exit_editor()
        editor.kill_children.set_active(False)
        editor.exit_editor()
        self.assertEqual(closed, [], "a mudança feita depois do aviso se perderia sem aviso")
        editor.exit_editor()
        self.assertEqual(closed, [True])

    def test_remapeamento_do_controle_que_nao_gravou_vai_na_proxima_gravacao(self):
        editor = self.open(BASE)
        editor.device_fingerprint = "serial:A"
        editor.remap_draft = dict(schema.DEFAULT_BUTTON_MAPPING, confirm=307, close=304)
        editor.keyboard_draft = dict(editor.keyboard_mapping)
        editor.pad_combo_draft = []
        FOLDER.chmod(0o555)
        self.assertFalse(editor.commit_remap_draft())
        FOLDER.chmod(0o755)
        self.assertTrue(editor.persist_changes())
        profile = stored()["button_mappings"]["serial:A"]
        self.assertEqual((profile["confirm"], profile["close"]), (307, 304))
        self.assertEqual(editor.button_mapping["confirm"], 307)

    def test_edicao_direta_que_nao_gravou_avisa_e_volta_com_o_que_foi_digitado(self):
        editor = self.open(BASE)
        editor.initial_edit_index = 0
        edited = {"name": "Um", "command": "/bin/novo", "arguments": "", "icon": "", "autostart_on_connect": False,
                  "autostart_devices": []}
        shown, warnings, pending = [], [], []

        def dialog(values, _details, direct, unsaved):
            shown.append(values[1])
            pending.append(unsaved)
            if len(shown) == 2:
                FOLDER.chmod(0o755)         # o usuário resolveu o problema e confirma de novo
            return edited

        FOLDER.chmod(0o555)
        with mock.patch.object(editor, "app_dialog", dialog), \
                mock.patch.object(editor, "warn_not_saved", lambda: warnings.append(editor.save_error), create=True):
            editor.open_initial_app_editor()
        self.assertEqual(shown, ["/bin/true", "/bin/novo"])
        self.assertEqual(pending, [False, True], "o que voltou à tela não está gravado: B pergunta")
        self.assertEqual(len(warnings), 1)
        self.assertEqual(stored()["applications"][0]["command"], "/bin/novo")

    def test_aviso_de_que_nao_gravou_mostra_o_motivo_e_fecha(self):
        editor = self.open(BASE)
        editor.save_error = "Não foi possível salvar as configurações: disco cheio."
        seen = []

        def answer():
            for window in cg.Gtk.Window.list_toplevels():
                if isinstance(window, cg.Gtk.MessageDialog):
                    seen.append(window.get_property("text"))
                    window.response(cg.Gtk.ResponseType.OK)
            return not seen

        cg.GLib.timeout_add(50, answer)
        editor.warn_not_saved()
        self.assertEqual(seen, [editor.save_error])

    def test_depois_de_resolver_o_problema_sair_salva(self):
        editor = self.open(BASE)
        editor.confirm.set_active(False)
        FOLDER.chmod(0o555)
        editor.exit_editor()
        FOLDER.chmod(0o755)
        editor.exit_editor()
        self.assertFalse(stored()["confirm_before_launch"])
