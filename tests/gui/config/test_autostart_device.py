"""0.11.1: iniciar um app automaticamente quando um controle ESPECÍFICO conectar (catálogo de conhecidos,
mesmo desconectado) + janela "Configurar iniciador" aberta pelo Launcher vai para a frente."""
import json
import shutil
import subprocess
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from launcher import rules  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from config.store import STORE  # noqa: E402
from evdev import ecodes  # noqa: E402
import monitor_support  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from config import schema  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": "", "autostart_on_connect": True,
                      "autostart_device": "serial:8BIT"}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def seed_catalog():
    device_catalog.record_devices([
        {"id": "serial:8BIT", "name": "8BitDo Ultimate", "detail": "8BIT"},
        {"id": "serial:XBOX", "name": "Xbox Wireless", "detail": "XBOX"},
    ])


class Rules(unittest.TestCase):
    APPS = [
        {"name": "A", "command": "x", "autostart_on_connect": True, "autostart_devices": ["serial:8BIT"]},
        {"name": "B", "command": "x", "autostart_on_connect": True},
        {"name": "C", "command": "x", "autostart_on_connect": False, "autostart_devices": ["serial:XBOX"]},
    ]

    def test_controle_especifico_vale_so_para_ele(self):
        self.assertEqual(rules.autostart_application_index(self.APPS, "serial:8BIT", set()), 0)
        self.assertIsNone(rules.autostart_application_index(self.APPS[:1], "serial:XBOX", {"serial:XBOX"}))

    def test_sem_controle_especifico_usa_a_lista_de_selecionados(self):
        self.assertEqual(rules.autostart_application_index(self.APPS, "serial:XBOX", {"serial:XBOX"}), 1)
        self.assertIsNone(rules.autostart_application_index(self.APPS, "serial:XBOX", set()))

    def test_app_desmarcado_nunca_inicia(self):
        self.assertIsNone(rules.autostart_application_index(self.APPS[2:], "serial:XBOX", {"serial:XBOX"}))

    def test_ids_especificos(self):
        self.assertEqual(rules.autostart_device_ids(self.APPS), {"serial:8BIT"})

    def test_normalizacao_da_configuracao(self):
        write_config({**sample_config(), "applications": [
            {"name": "A", "command": "/bin/true", "autostart_on_connect": True, "autostart_devices": [" serial:8BIT "]},
            {"name": "B", "command": "/bin/true"}]})
        apps = STORE.load()["applications"]
        self.assertEqual(apps[0]["autostart_devices"], ["serial:8BIT"])
        self.assertEqual(apps[1]["autostart_devices"], [])


class FakeDevice:
    name = "8BitDo Ultimate"

    def __init__(self, path):
        self.path = path

    def capabilities(self):
        return {ecodes.EV_KEY: [ecodes.BTN_SOUTH]}

    def close(self):
        pass


class MonitorOpensForSpecificController(unittest.TestCase):
    def setUp(self):
        base = HOME / ".config" / "fastpad"
        for name in ("known_devices.json", "known_devices.lock", "config.json"):
            (base / name).unlink(missing_ok=True)
        self.launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
        self.launcher.watchers = {}
        self.launcher.device_fingerprints = {}
        self.launcher.fingerprint_nodes = {}
        self.launcher.open_apps = monitor_support.open_apps()
        self.launcher.recent_devices = {}
        self.launcher.active_prompt = None
        self.launcher.watch_controller = lambda *a, **k: None
        self.offered = []
        self.launcher.offer = lambda *a, **k: self.offered.append((a, k))
        self.original = cl.evdev.InputDevice
        cl.evdev.InputDevice = FakeDevice

    def tearDown(self):
        cl.evdev.InputDevice = self.original

    def connect(self, serial, any_controller, device):
        write_config({**sample_config(), "any_controller": any_controller, "autolaunch_devices": [],
                        "applications": [{"name": "A", "command": "/bin/true", "arguments": "",
                                          "autostart_on_connect": True, "autostart_devices": [device] if device else []}]})
        self.launcher.fingerprint_nodes = {}
        self.offered.clear()
        self.launcher.register_gamepad("/dev/input/event7", {"ID_SERIAL_SHORT": serial}, initial=False)
        monitor_support.settle()

    def test_com_qualquer_controle_desligado_o_controle_do_app_abre_o_launcher(self):
        self.connect("8BIT", False, "serial:8BIT")
        self.assertEqual(len(self.offered), 1)

    def test_outro_controle_nao_abre_quando_so_um_esta_liberado(self):
        self.connect("OUTRO", False, "serial:8BIT")
        self.assertEqual(self.offered, [])


class VariosControles(unittest.TestCase):
    """0.13.1: um app pode ter VÁRIOS controles específicos (`autostart_devices`). O campo único antigo saiu na 1.0.0-beta.3."""

    APPS = [{"name": "A", "command": "x", "autostart_on_connect": True,
             "autostart_devices": ["serial:8BIT", "serial:XBOX"]}]

    def test_lista_sem_vazios_nem_repetidos(self):
        read = schema.app_autostart_devices
        self.assertEqual(read(self.APPS[0]), ["serial:8BIT", "serial:XBOX"])
        self.assertEqual(read({}), [])
        self.assertEqual(read({"autostart_devices": [" a ", "a", "", None, "b"]}), ["a", "b"])
        self.assertEqual(read({"autostart_devices": "serial:8BIT"}), [], "tipo errado é ignorado")

    def test_vale_para_cada_um_da_lista_e_so_para_eles(self):
        for device in ("serial:8BIT", "serial:XBOX"):
            self.assertEqual(rules.autostart_application_index(self.APPS, device, set()), 0, device)
        self.assertIsNone(rules.autostart_application_index(self.APPS, "serial:OUTRO", {"serial:OUTRO"}))
        self.assertEqual(rules.autostart_device_ids(self.APPS), {"serial:8BIT", "serial:XBOX"})

    def test_controle_unico_de_ate_a_0130_vira_lista(self):
        """Sem isso o app, com início automático ligado, passaria a abrir com qualquer controle."""
        write_config({**sample_config(), "config_version": 11, "applications": [
            {"name": "A", "command": "/bin/true", "autostart_on_connect": True, "autostart_device": " serial:8BIT "},
            {"name": "B", "command": "/bin/true", "autostart_on_connect": True, "autostart_device": "serial:VELHO",
             "autostart_devices": ["serial:XBOX", "serial:8BIT"]},
            {"name": "C", "command": "/bin/true", "autostart_device": ""}]})
        for load in (STORE.load, cg.STORE.load):
            apps = load()["applications"]
            self.assertEqual([app["autostart_devices"] for app in apps],
                             [["serial:8BIT"], ["serial:XBOX", "serial:8BIT"], []])
            self.assertTrue(all("autostart_device" not in app for app in apps))


class DialogChoice(unittest.TestCase):
    """0.13.1: os controles específicos são escolhidos numa TABELA (como "Controles conhecidos", simplificada),
    marcando um ou mais. (Em 0.11.3–0.13.0 era um menu com um só.)"""

    def setUp(self):
        base = HOME / ".config" / "fastpad"
        (base / "known_devices.json").unlink(missing_ok=True)
        seed_catalog()
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1000, 800)
        gui_support.pump(400)

    def tearDown(self):
        self.e.win.destroy()

    def build(self, details):
        dialog = self.e.build_app_dialog(("App", "/bin/true", ""), details)
        dialog.show_all()
        gui_support.pump(200)
        return dialog, dialog.app_dialog_parts

    @staticmethod
    def rows(parts):
        return {row[3]: (row[0], row[1], row[2]) for row in parts["device_store"]}

    @staticmethod
    def click(parts, identifier):
        """Duplo clique / Enter na linha do controle."""
        for index, row in enumerate(parts["device_store"]):
            if row[3] == identifier:
                path = Gtk.TreePath.new_from_indices([index])
                parts["device_view"].row_activated(path, parts["device_view"].get_column(1))
                return
        raise AssertionError(identifier)

    def test_lista_os_conhecidos_mesmo_desconectados(self):
        dialog, parts = self.build({})
        try:
            rows = self.rows(parts)
            self.assertEqual(rows["serial:8BIT"], (False, "8BitDo Ultimate", "Desconectado"))
            self.assertEqual(rows["serial:XBOX"], (False, "Xbox Wireless", "Desconectado"))
            titles = [column.get_title() for column in parts["device_view"].get_columns()]
            self.assertEqual(titles, ["Iniciar", "Controle", "Estado"])
        finally:
            dialog.destroy()

    def test_controle_salvo_que_sumiu_do_catalogo_continua_na_tabela_marcado(self):
        dialog, parts = self.build({"autostart_on_connect": True, "autostart_devices": ["serial:SUMIU"]})
        try:
            checked, name, state = self.rows(parts)["serial:SUMIU"]
            self.assertTrue(checked)
            self.assertIn("SUMIU", name)
            self.assertEqual(state, "Removido da lista")
        finally:
            dialog.destroy()

    def test_nomes_repetidos_mostram_o_identificador(self):
        device_catalog.record_devices([{"id": "serial:XBOX2", "name": "Xbox Wireless", "detail": "XBOX2"}])
        dialog, parts = self.build({})
        try:
            names = [row[1] for row in parts["device_store"]]
            self.assertIn("Xbox Wireless (XBOX)", names)
            self.assertIn("Xbox Wireless (XBOX2)", names)
            self.assertIn("8BitDo Ultimate", names, "nome único não precisa do identificador")
        finally:
            dialog.destroy()

    def test_marcar_desativa_a_caixa_de_qualquer_controle_e_desmarcar_tudo_reativa(self):
        dialog, parts = self.build({"autostart_on_connect": True, "autostart_devices": []})
        try:
            self.assertTrue(parts["autostart"].get_active())
            self.click(parts, "serial:8BIT")
            self.assertFalse(parts["autostart"].get_active())
            self.assertFalse(parts["autostart"].get_sensitive())
            self.click(parts, "serial:XBOX")
            self.click(parts, "serial:8BIT")
            self.assertFalse(parts["autostart"].get_sensitive(), "ainda há um marcado")
            self.click(parts, "serial:XBOX")
            self.assertTrue(parts["autostart"].get_sensitive())
            self.assertFalse(parts["autostart"].get_active(), "reativa, mas não volta marcada sozinha")
        finally:
            dialog.destroy()

    def test_caixa_de_marcar_da_coluna_tambem_funciona(self):
        dialog, parts = self.build({})
        try:
            renderer = parts["device_view"].get_column(0).get_cells()[0]
            renderer.emit("toggled", "0")
            self.assertTrue(parts["device_store"][0][0])
        finally:
            dialog.destroy()

    def test_salvos_aparecem_marcados(self):
        dialog, parts = self.build({"autostart_on_connect": True,
                                    "autostart_devices": ["serial:XBOX", "serial:8BIT"]})
        try:
            self.assertEqual({k for k, v in self.rows(parts).items() if v[0]}, {"serial:8BIT", "serial:XBOX"})
            self.assertFalse(parts["autostart"].get_sensitive())
        finally:
            dialog.destroy()

    def run_dialog(self, steps, details):
        errors = []

        def drive():
            dialog = self.e.active_app_dialog
            if dialog is None:
                return True
            try:                      # um erro aqui não pode deixar o diálogo aberto (o teste travaria)
                steps(dialog.app_dialog_parts)
                dialog.response(Gtk.ResponseType.OK)
            except Exception as exc:
                errors.append(exc)
                dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(300, drive)
        result = self.e.app_dialog(("App", "/bin/true", ""), details)
        if errors:
            raise errors[0]
        return result

    def test_salvar_dois_controles(self):
        def steps(parts):
            self.click(parts, "serial:XBOX")
            self.click(parts, "serial:8BIT")
        result = self.run_dialog(steps, {})
        self.assertEqual(sorted(result["autostart_devices"]), ["serial:8BIT", "serial:XBOX"])
        self.assertTrue(result["autostart_on_connect"])

    def test_salvar_sem_mexer_mantem_a_ordem_gravada(self):
        details = {"autostart_on_connect": True, "autostart_devices": ["serial:XBOX", "serial:8BIT"]}
        result = self.run_dialog(lambda parts: None, details)
        self.assertEqual(result["autostart_devices"], ["serial:XBOX", "serial:8BIT"])

    def test_salvar_qualquer_controle(self):
        result = self.run_dialog(lambda parts: parts["autostart"].set_active(True), {})
        self.assertTrue(result["autostart_on_connect"])
        self.assertEqual(result["autostart_devices"], [])

    def test_salvar_sem_nada(self):
        result = self.run_dialog(lambda parts: None, {})
        self.assertFalse(result["autostart_on_connect"])
        self.assertEqual(result["autostart_devices"], [])

    def test_navegacao_pelo_controle_percorre_as_linhas_e_o_a_marca(self):
        dialog, parts = self.build({})
        edits = []
        try:
            self.e.active_app_dialog = dialog
            self.e.active_window = lambda: dialog
            self.e.edit_app = lambda *a: edits.append(a)
            view = parts["device_view"]
            row = lambda: view.get_cursor()[0].get_indices()[0]
            parts["fields"][-1].grab_focus()
            self.e.navigate_focus("down")
            self.assertIs(dialog.get_focus(), view)
            self.assertEqual(row(), 0)
            self.e.navigate_focus("down")
            self.assertEqual(row(), 1)
            self.e.activate_focused()
            self.assertTrue(parts["device_store"][1][0])
            self.assertEqual(edits, [], "A na tabela não pode abrir outro editor")
            self.e.navigate_focus("down")              # passa da última linha: sai da tabela
            self.assertIs(dialog.get_focus(), parts["shortcuts"]["parts"]["choose"],
                          "a caixa 'qualquer' está desativada: vem a linha dos atalhos (beta.7)")
            self.e.navigate_focus("up")
            self.assertIs(dialog.get_focus(), view)
            self.assertEqual(row(), 1, "entrando por baixo vai para a última linha")
            self.e.navigate_focus("up")
            self.e.navigate_focus("up")
            self.assertIs(dialog.get_focus(), parts["fields"][-1])
        finally:
            del self.e.active_window
            self.e.active_app_dialog = None
            dialog.destroy()

    def test_teclado_setas_percorrem_e_espaco_ou_enter_marcam(self):
        dialog, parts = self.build({})
        try:
            self.e.active_app_dialog = dialog
            self.e.active_window = lambda: dialog
            key = lambda keyval: self.e.on_keyboard_key(
                dialog, types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0), hardware_keycode=0))
            parts["fields"][-1].grab_focus()
            key(Gdk.KEY_Down)
            key(Gdk.KEY_space)
            self.assertTrue(parts["device_store"][0][0], "Espaço marca a linha")
            key(Gdk.KEY_Down)
            key(Gdk.KEY_Return)
            self.assertTrue(parts["device_store"][1][0], "Enter marca a linha")
            key(Gdk.KEY_Return)
            self.assertFalse(parts["device_store"][1][0], "e desmarca")
        finally:
            del self.e.active_window
            self.e.active_app_dialog = None
            dialog.destroy()

    def edges(self, dialog, widget):
        x, y = widget.translate_coordinates(dialog, 0, 0)
        return x, x + widget.get_allocated_width(), y

    def test_tabela_alinha_com_os_campos_e_vem_primeiro(self):
        dialog, parts = self.build({})
        try:
            field = self.edges(dialog, parts["fields"][1])[:2]      # o nome (0) fica ao lado do ícone (beta.7)
            self.assertEqual(self.edges(dialog, parts["device_scroll"])[:2], field)
            self.assertEqual(self.edges(dialog, parts["device_label"])[0], field[0])
            top = self.edges(dialog, parts["device_scroll"])[2]
            self.assertLess(top, self.edges(dialog, parts["autostart"])[2])
            order = parts["widgets"]
            self.assertLess(order.index(parts["device_view"]), order.index(parts["autostart"]))
        finally:
            dialog.destroy()

    def test_cabe_na_tela_com_muitos_controles(self):
        device_catalog.record_devices([{"id": f"serial:N{i}", "name": f"Controle {i}"} for i in range(8)])
        dialog, parts = self.build({})
        try:
            gui_support.pump(200)
            height = parts["device_scroll"].get_allocated_height()
            row = parts["device_view"].get_background_area(
                Gtk.TreePath.new_from_indices([0]), parts["device_view"].get_column(1)).height
            self.assertLessEqual(height, row * 3 + 70, "no máximo três linhas visíveis (mais o cabeçalho)")
            self.assertGreaterEqual(height, row * 3, "as três linhas aparecem inteiras")
            self.assertLessEqual(dialog.get_allocated_height(), 1000, "cabe numa tela de 1080 com o painel")
        finally:
            dialog.destroy()

    def test_sem_controle_conhecido_mostra_aviso_que_nao_se_marca(self):
        (HOME / ".config" / "fastpad" / "known_devices.json").unlink(missing_ok=True)
        self.e.known_device_cache = {}
        dialog, parts = self.build({})
        try:
            self.assertEqual(len(parts["device_store"]), 1)
            self.assertIn("Nenhum controle conhecido", parts["device_store"][0][1])
            parts["device_view"].row_activated(Gtk.TreePath.new_from_indices([0]), parts["device_view"].get_column(1))
            self.assertFalse(parts["device_store"][0][0])
            self.assertTrue(parts["autostart"].get_sensitive())
        finally:
            dialog.destroy()

    def test_salvo_e_gravado_na_configuracao(self):
        index = 0
        self.assertEqual(self.e.store[index][6], "serial:8BIT")
        self.e._apply_app_dialog_values(index, {
            "name": "App", "command": "/bin/true", "arguments": "", "icon": "", "autostart_on_connect": True,
            "autostart_devices": ["serial:XBOX", "serial:8BIT"]})
        saved = self.e.collect_config()["applications"][0]
        self.assertEqual(saved["autostart_devices"], ["serial:XBOX", "serial:8BIT"])

    def test_configuracao_antiga_sem_o_campo_abre_como_qualquer_controle(self):
        data = json.loads(json.dumps(BASE))
        del data["applications"][0]["autostart_device"]
        gui_support.write_config(HOME, data)
        other = cg.Editor()
        try:
            gui_support.pump(300)
            self.assertEqual(other.store[0][6], "")
        finally:
            other.win.destroy()


class DirectEditorInFront(unittest.TestCase):
    """O editor aberto pelo Launcher é outro processo; a janela nascia atrás do Launcher (keep-above)."""

    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        gui_support.pump(300)
        self.calls = []
        self.saved_keep = Gtk.Window.set_keep_above
        self.saved_front = cg.Editor.bring_to_front
        Gtk.Window.set_keep_above = lambda w, flag: self.calls.append(("keep_above", flag, w.get_title()))
        cg.Editor.bring_to_front = staticmethod(lambda w: self.calls.append(("front", w.get_title())))

    def tearDown(self):
        Gtk.Window.set_keep_above = self.saved_keep
        cg.Editor.bring_to_front = self.saved_front
        self.e.win.destroy()

    def open(self, direct):
        GLib.timeout_add(300, lambda: (self.e.active_app_dialog.response(Gtk.ResponseType.CANCEL), False)[1])
        self.e.app_dialog(("App", "/bin/true", ""), {}, direct=direct)

    def test_direto_fica_acima_e_e_trazido_para_a_frente(self):
        self.open(True)
        self.assertIn(("keep_above", True, "Configurar iniciador"), self.calls)
        self.assertIn(("front", "Configurar iniciador"), self.calls)

    def test_dialogo_normal_nao_forca_nada(self):
        self.open(False)
        self.assertEqual([c for c in self.calls if c[0] == "front"], [])
        self.assertNotIn(("keep_above", True, "Configurar iniciador"), self.calls)

    def test_bring_to_front_ativa_a_janela_pelo_gerenciador(self):
        cg.Editor.bring_to_front = self.saved_front
        ran = []
        saved_run, saved_which = subprocess.run, shutil.which
        subprocess.run = lambda cmd, **kw: ran.append(cmd)
        shutil.which = lambda name: "/usr/bin/" + name
        dialog = Gtk.Dialog(title="Qualquer")
        try:
            dialog.show_all()
            gui_support.pump(200)
            cg.Editor.bring_to_front(dialog)
            gui_support.pump(500)
        finally:
            subprocess.run, shutil.which = saved_run, saved_which
            dialog.destroy()
        self.assertTrue(ran and ran[0][1] == "windowactivate", ran)
