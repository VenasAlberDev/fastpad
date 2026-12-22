"""0.10.20: remover (esquecer) controles conhecidos: catálogo, perfil de botões, 'abrir ao conectar' e interface."""
import json
import unittest

import gui_support

HOME = gui_support.bootstrap()

from launcher import rules  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None

PAD_A = {"id": "serial:AAA111", "name": "Pad A", "detail": "AAA111"}
PAD_B = {"id": "serial:BBB222", "name": "Pad B", "detail": "BBB222"}
CONFIG = HOME / ".config" / "fastpad" / "config.json"
CONFIG_DIR = HOME / ".config" / "fastpad"
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [{"id": "serial:AAA111", "name": "Pad A"}, {"id": "serial:BBB222", "name": "Pad B"}],
    "button_mapping": {},
    "button_mappings": {"serial:AAA111": {"confirm": 305, "back": 304}, "serial:BBB222": {"confirm": 304, "back": 305}},
}


def ids(editor):
    return [row[2] for row in editor.device_store]


class CatalogForget(unittest.TestCase):
    def setUp(self):
        for name in ("known_devices.json", "known_devices.lock", "known_devices.json.corrupt"):
            (CONFIG_DIR / name).unlink(missing_ok=True)

    def test_esquece_so_o_controle_pedido(self):
        device_catalog.record_devices([PAD_A, PAD_B])
        self.assertTrue(device_catalog.forget_device("serial:AAA111"))
        self.assertEqual(list(device_catalog.load_known_devices()), ["serial:BBB222"])

    def test_inexistente_ou_vazio_nao_faz_nada(self):
        device_catalog.record_devices([PAD_A])
        self.assertFalse(device_catalog.forget_device("serial:NAO-EXISTE"))
        self.assertFalse(device_catalog.forget_device(""))
        self.assertFalse(device_catalog.forget_device(None))
        self.assertEqual(list(device_catalog.load_known_devices()), ["serial:AAA111"])

    def test_catalogo_corrompido_nao_e_tocado(self):
        path = device_catalog.catalog_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{ isto não é json", encoding="utf-8")
        self.assertFalse(device_catalog.forget_device("serial:AAA111"))
        self.assertEqual(path.read_text(encoding="utf-8"), "{ isto não é json")

    def test_registrar_de_novo_depois_de_esquecer_cria_um_controle_novo(self):
        device_catalog.record_devices([PAD_A], now=1_000_000.0)
        device_catalog.forget_device("serial:AAA111")
        device_catalog.record_devices([PAD_A], now=2_000_000.0)
        record = device_catalog.load_known_devices()["serial:AAA111"]
        self.assertEqual(record["first_seen"], record["last_seen"])
        self.assertTrue(record["first_seen"].startswith("1970-01-24"))   # 2_000_000 s: não herdou a data antiga


class UiBase(unittest.TestCase):
    CONFIG_DATA = BASE

    def setUp(self):
        for name in ("known_devices.json", "known_devices.lock", "known_devices.json.corrupt"):
            (CONFIG_DIR / name).unlink(missing_ok=True)
        self.connected = []
        devices_section.scan_connected_gamepads = lambda: list(self.connected)
        gui_support.write_config(HOME, self.CONFIG_DATA)
        self.e = cg.Editor()
        self.e.win.resize(1100, 900)
        gui_support.pump_until(lambda: not self.e.device_scan_pending, 3000)
        gui_support.pump(200)
        self.asked = []
        self.answer = True

        def fake_confirm(name):
            self.asked.append(name)
            return self.answer
        self.e.confirm_remove_device = fake_confirm

    def tearDown(self):
        self.e.win.destroy()

    def rescan(self):
        self.e.refresh_device_list()
        gui_support.pump_until(lambda: not self.e.device_scan_pending, 3000)
        gui_support.pump(80)

    def select(self, identifier):
        index = ids(self.e).index(identifier)
        self.e.device_view.set_cursor(Gtk.TreePath.new_from_indices([index]))
        gui_support.pump(60)



class RemoveDeviceAutostart(UiBase):
    """Code review da 1.0.0-beta.1: o controle removido continuava no início automático
    dos apps (`autostart_devices`) e seguia abrindo o Launcher e iniciando o app."""
    CONFIG_DATA = dict(BASE, applications=[
        {"name": "Só A", "command": "/bin/true", "arguments": "", "autostart_on_connect": True,
         "autostart_devices": ["serial:AAA111"]},
        {"name": "A e B", "command": "/bin/true", "arguments": "", "autostart_on_connect": True,
         "autostart_devices": ["serial:AAA111", "serial:BBB222"]},
        {"name": "Só B", "command": "/bin/true", "arguments": "", "autostart_on_connect": True,
         "autostart_devices": ["serial:BBB222"]},
    ], default_application="Só A")

    def remove_a(self):
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        gui_support.pump(100)
        return {app["name"]: app for app in json.loads(CONFIG.read_text())["applications"]}

    def test_controle_removido_sai_do_inicio_automatico_de_cada_app(self):
        apps = self.remove_a()
        self.assertEqual(apps["A e B"]["autostart_devices"], ["serial:BBB222"])
        self.assertTrue(apps["A e B"]["autostart_on_connect"])
        self.assertEqual(apps["Só B"]["autostart_devices"], ["serial:BBB222"], "app de outro controle intacto")

    def test_app_que_so_tinha_o_controle_removido_nao_vira_inicio_para_qualquer_controle(self):
        apps = self.remove_a()
        self.assertEqual(apps["Só A"]["autostart_devices"], [])
        # Sem controles específicos, o início automático valeria para os controles da lista "Abrir".
        self.assertFalse(apps["Só A"]["autostart_on_connect"])

    def test_salvar_depois_de_remover_nao_devolve_o_controle_aos_apps(self):
        """Beta.13 (possível defeito 1 do plano): a remoção limpava o disco e `self.data`, mas as linhas da tabela
        de aplicativos guardavam o controle; Abrir Launcher ou Sair gravava a tabela e ele voltava."""
        self.remove_a()
        self.assertTrue(self.e.persist_changes())
        apps = {app["name"]: app for app in json.loads(CONFIG.read_text())["applications"]}
        self.assertEqual(apps["Só A"]["autostart_devices"], [])
        self.assertFalse(apps["Só A"]["autostart_on_connect"])
        self.assertEqual(apps["A e B"]["autostart_devices"], ["serial:BBB222"])
        self.assertNotIn("serial:AAA111", rules.autostart_device_ids(list(apps.values())))

    def test_editar_o_app_depois_de_remover_nao_mostra_o_controle_marcado(self):
        self.remove_a()
        details = self.e._app_details(0)
        self.assertNotIn("serial:AAA111", details.get("autostart_devices", []))
        self.assertFalse(details.get("autostart_on_connect"))

    def test_o_monitor_nao_considera_mais_o_controle_removido(self):
        import monitor_main as cl
        apps = list(self.remove_a().values())
        self.assertNotIn("serial:AAA111", rules.autostart_device_ids(apps))
        self.assertIsNone(rules.autostart_application_index(apps, "serial:AAA111", set()))


class RemoveDeviceUi(UiBase):
    def test_remover_desconectado_apaga_de_tudo(self):
        self.assertEqual(sorted(ids(self.e)), ["serial:AAA111", "serial:BBB222"])
        profiles = {identifier: {"304": {"kind": "command", "value": "true"}} for identifier in ids(self.e)}
        self.e.data["mouse_profiles"] = profiles
        self.assertTrue(self.e.persist_changes())
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        gui_support.pump(100)
        self.assertEqual(self.asked, ["Pad A"])
        self.assertEqual(ids(self.e), ["serial:BBB222"])
        saved = json.loads(CONFIG.read_text())
        self.assertEqual([d["id"] for d in saved["autolaunch_devices"]], ["serial:BBB222"])
        self.assertEqual(list(saved["button_mappings"]), ["serial:BBB222"], "o perfil de botões dele também some")
        self.assertEqual(list(saved["mouse_profiles"]), ["serial:BBB222"], "e as funções dele no modo mouse")
        self.assertEqual(list(device_catalog.load_known_devices()), ["serial:BBB222"])
        self.assertIn("removido", self.e.status.get_text())

    def test_nao_ressuscita_nem_ao_reescanear_nem_ao_reabrir(self):
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        self.rescan()
        self.assertNotIn("serial:AAA111", ids(self.e))
        self.e.win.destroy()
        self.e = cg.Editor()
        gui_support.pump_until(lambda: not self.e.device_scan_pending, 3000)
        self.assertNotIn("serial:AAA111", ids(self.e))

    def test_cancelar_nao_remove_nada(self):
        self.answer = False
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        self.assertEqual(self.asked, ["Pad A"])
        self.assertEqual(sorted(ids(self.e)), ["serial:AAA111", "serial:BBB222"])
        self.assertEqual(len(json.loads(CONFIG.read_text())["autolaunch_devices"]), 2)
        self.assertIn("serial:AAA111", device_catalog.load_known_devices())

    def test_conectado_nao_pode_ser_removido_e_nem_pergunta(self):
        self.connected = [PAD_A]
        self.rescan()
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        self.assertEqual(self.asked, [])
        self.assertIn("serial:AAA111", ids(self.e))
        self.assertIn("conectado", self.e.status.get_text().lower())

    def test_sem_selecao_pede_para_selecionar(self):
        self.e.device_view.get_selection().unselect_all()
        self.e.remove_device_button.clicked()
        self.assertEqual(self.asked, [])
        self.assertIn("Selecione", self.e.status.get_text())

    def test_linha_de_aviso_sem_controles_nao_e_removivel(self):
        for identifier in ("serial:AAA111", "serial:BBB222"):
            self.select(identifier)
            self.e.remove_device_button.clicked()
        gui_support.pump(150)
        self.assertEqual(len(self.e.device_store), 1)
        self.assertEqual(self.e.device_store[0][2], "")
        self.e.device_view.set_cursor(Gtk.TreePath.new_from_indices([0]))
        asked_before = len(self.asked)
        self.e.remove_device_button.clicked()
        self.assertEqual(len(self.asked), asked_before)

    def test_ao_reconectar_volta_como_controle_novo_e_sem_o_perfil_antigo(self):
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        self.connected = [PAD_A]
        self.rescan()
        rows = {row[2]: tuple(row) for row in self.e.device_store}
        self.assertEqual(rows["serial:AAA111"][0], False, "volta sem 'Abrir' marcado")
        self.assertNotIn("serial:AAA111", json.loads(CONFIG.read_text())["button_mappings"])

    def test_salvar_depois_de_remover_nao_traz_o_controle_de_volta(self):
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        data = self.e.collect_config()
        self.assertEqual([d["id"] for d in data["autolaunch_devices"]], ["serial:BBB222"])

    def test_remover_um_nao_mexe_na_marcacao_abrir_do_outro(self):
        self.e.device_store[ids(self.e).index("serial:BBB222")][0] = True
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        self.assertEqual([(r[2], r[0]) for r in self.e.device_store], [("serial:BBB222", True)])


class RemoveDeviceNavigation(UiBase):
    def test_a_selecao_da_tabela_sobrevive_ao_foco_ir_para_o_botao_remover(self):
        self.select("serial:AAA111")
        last = len(self.e.device_store) - 1
        self.e._focus(self.e.device_view, select_tree=True, row_index=last)
        gui_support.pump(80)
        self.e.navigate_focus("down")
        gui_support.pump(200)
        self.assertIs(self.e.win.get_focus(), self.e.remove_device_button)
        self.assertIsNotNone(self.e.selected_device_index(), "a linha precisa continuar selecionada")

    def test_pelo_controle_descer_ate_remover_e_confirmar(self):
        last = len(self.e.device_store) - 1
        self.e._focus(self.e.device_view, select_tree=True, row_index=last)
        removed_name = self.e.device_store[last][1]
        gui_support.pump(80)
        self.e.navigate_focus("down")
        gui_support.pump(200)
        self.e.activate_focused()
        gui_support.pump(100)
        self.assertEqual(self.asked, [removed_name])
        self.assertEqual(len(self.e.device_store) + 0, 1)

    def test_de_remover_sobe_de_volta_a_tabela_e_desce_para_o_modo_mouse(self):
        self.e._focus(self.e.remove_device_button)
        self.e.navigate_focus("up")
        gui_support.pump(100)
        self.assertIs(self.e.win.get_focus(), self.e.device_view)
        self.e._focus(self.e.remove_device_button)
        self.e.navigate_focus("down")
        gui_support.pump(100)
        self.assertIs(self.e.win.get_focus(), self.e.mouse_buttons_button)


class RealConfirmDialog(UiBase):
    """O diálogo de confirmação de verdade (sem o stub): Cancelar é o padrão e o foco inicial."""

    def setUp(self):
        super().setUp()
        del self.e.confirm_remove_device            # volta ao método real

    def respond_later(self, response, check=None):
        def tick():
            dialog = self.e.confirm_remove_dialog
            if dialog is None:
                return True
            if check:
                check(dialog)
            dialog.response(response)
            return False
        GLib.timeout_add(300, tick)

    def test_cancelar_e_o_foco_inicial_e_o_padrao(self):
        seen = {}

        def check(dialog):
            seen["focus"] = dialog.get_focus().get_label() if dialog.get_focus() else None
            seen["title"] = dialog.get_property("text")
        self.respond_later(Gtk.ResponseType.CANCEL, check)
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        self.assertEqual(seen["focus"], "Cancelar")
        self.assertIn("Pad A", seen["title"])
        self.assertEqual(sorted(ids(self.e)), ["serial:AAA111", "serial:BBB222"])

    def test_confirmar_de_verdade_remove(self):
        self.respond_later(Gtk.ResponseType.OK)
        self.select("serial:BBB222")
        self.e.remove_device_button.clicked()
        self.assertEqual(ids(self.e), ["serial:AAA111"])

    def test_b_do_controle_fecha_o_dialogo_como_cancelar(self):
        def press_back():
            self.e.dispatch_navigation("back")
            return False
        GLib.timeout_add(300, press_back)
        self.select("serial:AAA111")
        self.e.remove_device_button.clicked()
        self.assertEqual(sorted(ids(self.e)), ["serial:AAA111", "serial:BBB222"])
