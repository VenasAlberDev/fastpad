"""Atalho global com uma tela já aberta: traz de volta ao foco; com ela em foco, fecha (validação da beta.3)."""
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config.store import STORE  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import sample_config  # noqa: E402
import paths  # noqa: E402
from system import open_screen  # noqa: E402

cl.initialize_runtime_dependencies()
from gi.repository import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = {**sample_config(), "confirm_before_launch": True}
A, LB, RB, SELECT, START, HOME_BTN = 304, 310, 311, 314, 315, 316


def key(code, value=1):
    return types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value)


class LauncherCase(unittest.TestCase):
    def make(self, combo=(), active=True):
        dialog = launcher_window.ControllerDialog(None, {**CONFIG, "launcher_pad_combo": list(combo)})
        self.addCleanup(lambda: dialog.closed or dialog.close())
        dialog.show()
        gui_support.pump(200)
        dialog.window_has_focus = True
        dialog.window.is_active = lambda: active
        return dialog

    def editor_on_top(self, dialog):
        """Põe o editor do iniciador (outro processo) por cima: `ended` anota quando ele é encerrado."""
        ended = []
        process = types.SimpleNamespace(returncode=None)
        process.poll = lambda: process.returncode
        process.terminate = lambda: ended.append(1)

        def wait(timeout=None):
            process.returncode = -15
            return -15
        process.wait = wait
        dialog.app_editor_active = True
        dialog.app_editor_name = dialog.apps[0]["name"]
        dialog.app_editor_process = process
        return ended


class LauncherToggle(LauncherCase):
    def test_em_foco_fecha(self):
        dialog = self.make()
        dialog.toggle_by_shortcut()
        self.assertTrue(dialog.closed)

    def test_sem_foco_volta_para_a_frente_e_nao_fecha(self):
        dialog = self.make(active=False)
        dialog.focus_acquired = True
        asked = []
        dialog.request_focus = lambda: asked.append(1)
        dialog.toggle_by_shortcut()
        self.assertEqual((dialog.closed, asked, dialog.focus_acquired), (False, [1], False))

    def test_com_o_editor_do_iniciador_por_cima_fecha_so_o_editor(self):
        """1.0.0 (3.4 da beta.13): antes fechava o editor e o Launcher juntos; agora volta ao Launcher."""
        for active in (True, False):
            with self.subTest(launcher_active=active):
                dialog = self.make(active=active)
                ended = self.editor_on_top(dialog)
                dialog.toggle_by_shortcut()
                self.assertEqual((dialog.closed, ended, dialog.app_editor_active), (False, [1], False))

    def test_editor_fechado_pelo_proprio_atalho_volta_ao_launcher(self):
        """O editor que recebe o atalho sai com 0, como no Cancelar: o Launcher por baixo volta."""
        dialog = self.make()
        self.editor_on_top(dialog)
        dialog.app_editor_process.returncode = 0
        dialog._poll_app_editor()
        self.assertEqual((dialog.closed, dialog.app_editor_active), (False, False))


class LauncherPad(LauncherCase):
    def press(self, dialog, *codes):
        for code in codes:
            dialog.process_event(key(code))
            gui_support.pump(30)

    def test_atalho_do_controle_com_o_editor_por_cima_fecha_so_o_editor(self):
        """Com o editor aberto o Launcher costuma perder o foco e ignorar o controle; se ainda o tiver, o atalho visto
        por ele também fecha só o editor. Combinação livre: no padrão, o SELECT sozinho abre as Configurações."""
        dialog = self.make([LB, A])
        ended = self.editor_on_top(dialog)
        self.press(dialog, LB, A)
        gui_support.pump_until(lambda: ended, 1000)
        self.assertEqual((dialog.closed, ended, dialog.app_editor_active), (False, [1], False))

    def test_atalho_padrao_fecha_sem_disparar_start_nem_select(self):
        dialog = self.make()
        dialog._perform_start_action = dialog._perform_select_action = lambda: self.fail("ação individual")
        self.press(dialog, START, SELECT, HOME_BTN)
        self.assertTrue(dialog.closed)
        gui_support.pump(600)

    def test_combinacao_livre_fecha_sem_iniciar_o_aplicativo(self):
        dialog = self.make([LB, A])
        dialog.activate_picker_selection = lambda: self.fail("A não pode agir: completou o atalho")
        self.press(dialog, LB, A)
        self.assertTrue(dialog.closed)

    def test_combinacao_livre_com_start_espera_antes_de_agir(self):
        dialog = self.make([START, SELECT])
        acted = []
        dialog._perform_start_action = lambda: acted.append("start")
        self.press(dialog, START)
        self.assertEqual(acted, [])
        dialog.process_event(key(START, 0))
        gui_support.pump_until(lambda: acted, 1000)
        self.assertEqual((acted, dialog.closed), (["start"], False))

    def test_botoes_de_antes_de_perder_o_foco_nao_contam(self):
        dialog = self.make([LB, RB])
        self.press(dialog, LB)
        dialog.on_window_focus_out()
        dialog.window_has_focus = True
        self.press(dialog, RB)
        self.assertFalse(dialog.closed)


class ConfigCase(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, CONFIG)
        # O atalho volta ao Launcher: nenhum processo de verdade é iniciado.
        self.launched = []
        self.launcher_exit = None               # None: o Launcher abriu e continua rodando
        patcher = mock.patch.object(cg.instance, "start", side_effect=lambda command: self.launched.append(command)
                                    or types.SimpleNamespace(poll=lambda: self.launcher_exit))
        patcher.start()
        self.addCleanup(patcher.stop)

    def open(self, active=True, **kwargs):
        editor = cg.Editor(**kwargs)
        self.alive = True
        editor.win.connect("destroy", lambda *_: setattr(self, "alive", False))
        self.addCleanup(lambda: self.alive and editor.win.destroy())
        editor.any_window_active = lambda: active
        gui_support.pump(250)
        return editor

    def closed(self):
        return gui_support.pump_until(lambda: not self.alive, 1500) or not self.alive


class ConfigToggle(ConfigCase):
    """Em foco, o atalho faz o que o B faz: salva e volta ao Launcher (teste da beta.13: antes só fechava)."""

    def test_em_foco_salva_volta_ao_launcher_e_fecha(self):
        editor = self.open()
        with mock.patch.object(editor, "persist_changes", wraps=editor.persist_changes) as saved:
            editor.toggle_by_shortcut()
            self.assertTrue(self.closed())
        self.assertEqual(saved.call_count, 1)
        self.assertEqual(len(self.launched), 1, "abre o Launcher")
        self.assertIn("--open-launcher", self.launched[0])

    def test_se_o_launcher_nao_abre_fica_aberta_e_o_atalho_volta_a_valer(self):
        editor = self.open()
        self.launcher_exit = 1
        editor.toggle_by_shortcut()
        self.assertTrue(gui_support.pump_until(lambda: "Launcher" in editor.status.get_text(), 2500))
        self.assertTrue(self.alive)
        self.launcher_exit = None
        editor.toggle_by_shortcut()
        self.assertTrue(self.closed())
        self.assertEqual(len(self.launched), 2)

    def test_sem_foco_volta_para_a_frente(self):
        editor = self.open(active=False)
        with mock.patch.object(editor, "bring_to_front") as front:
            editor.toggle_by_shortcut()
            gui_support.pump(300)
        front.assert_called_once_with(editor.win)
        self.assertTrue(self.alive)

    def test_fecha_as_janelas_abertas_por_cima(self):
        editor = self.open()
        # O diálogo roda o próprio laço: o atalho chega de dentro dele, como o sinal do monitor.
        opened = []

        def shortcut():
            opened.append(editor.active_remap_dialog is not None)
            editor.toggle_by_shortcut()
        cg.GLib.timeout_add(300, shortcut)
        editor.open_remap_dialog()
        self.assertTrue(self.closed())
        self.assertEqual(opened, [True])

    def test_nao_fecha_durante_uma_instalacao(self):
        editor = self.open()
        with mock.patch.object(editor, "any_window_active", return_value=True), \
                mock.patch.object(editor, "active_window", return_value=mock.Mock(busy=True)):
            editor.toggle_by_shortcut()
        gui_support.pump(200)
        self.assertTrue(self.alive and not editor.closed_by_shortcut)

    def shortcut_inside(self, editor, open_dialog):
        """Abre um diálogo pelo caminho real (roda o próprio laço) e manda o atalho de dentro dele."""
        seen = []

        def shortcut():
            seen.append(type(editor.active_window()).__name__)
            editor.toggle_by_shortcut()
        cg.GLib.timeout_add(300, shortcut)
        open_dialog()
        self.assertTrue(self.closed(), "a janela de configurações fecha")
        self.assertNotEqual(seen[0], "ConfigWindow", "o atalho chegou com o diálogo aberto")
        self.assertEqual(len(self.launched), 1, "volta ao Launcher")
        self.assertIn("--open-launcher", self.launched[0])

    def test_com_remapear_aberto_volta_ao_launcher(self):
        editor = self.open()
        self.shortcut_inside(editor, editor.open_remap_dialog)

    def test_com_a_edicao_de_aplicativo_aberta_volta_ao_launcher(self):
        editor = self.open()
        editor._focus(editor.view, select_tree=True, row_index=0)
        self.shortcut_inside(editor, editor.edit_app)

    def test_com_a_confirmacao_de_remover_aberta_volta_ao_launcher_sem_remover(self):
        editor = self.open()
        names = [app["name"] for app in STORE.load()["applications"]]
        editor._focus(editor.view, select_tree=True, row_index=0)
        self.shortcut_inside(editor, editor.remove_app_asking)
        self.assertEqual([app["name"] for app in STORE.load()["applications"]], names)

    def test_com_a_ajuda_aberta_volta_ao_launcher(self):
        editor = self.open()
        self.shortcut_inside(editor, editor.show_help)

    def test_dialogo_aberto_esta_ativo_e_o_primeiro_atalho_ja_volta_ao_launcher(self):
        """1.0.0 (3.3, log de 20/12): o diálogo aberto pelo controle não ganhava o foco; sem janela ativa, o primeiro
        atalho só trazia as configurações à frente, e os seguintes alternavam o Launcher ("fecha tudo")."""
        editor = cg.Editor()
        self.alive = True
        editor.win.connect("destroy", lambda *_: setattr(self, "alive", False))
        self.addCleanup(lambda: self.alive and editor.win.destroy())
        editor.win.present()
        gui_support.wait_shown(editor.win)
        gui_support.pump(250)
        editor._focus(editor.view, select_tree=True, row_index=0)
        seen = {}

        def shortcut():
            dialog = editor.active_window()
            if dialog is editor.win or not gui_support.shown(dialog):
                return True
            seen["dialog active"] = dialog.is_active()
            seen["any active"] = editor.any_window_active()
            editor.toggle_by_shortcut()
            return False
        cg.GLib.timeout_add(150, shortcut)
        editor.remove_app_asking()
        self.assertTrue(self.closed())
        self.assertEqual(seen, {"dialog active": True, "any active": True})
        self.assertEqual(len(self.launched), 1, "o primeiro atalho volta ao Launcher")

    def test_durante_e_logo_apos_a_captura_de_tecla_nao_fecha(self):
        editor = self.open()
        editor.keyboard_capture_dialog = object()
        editor.toggle_by_shortcut()
        editor.keyboard_capture_dialog = None
        editor.capture_ended = time.monotonic()
        editor.toggle_by_shortcut()
        gui_support.pump(300)
        self.assertTrue(self.alive)
        editor.capture_ended = time.monotonic() - 2
        editor.toggle_by_shortcut()
        self.assertTrue(self.closed())

    def test_captura_real_marca_o_fim(self):
        editor = self.open()
        self.addCleanup(editor.prepare_remap_dialog().destroy)
        before = time.monotonic()
        cg.GLib.timeout_add(150, lambda: editor.keyboard_capture_dialog.response(Gtk.ResponseType.CANCEL))
        editor._begin_keyboard_capture("confirm")
        self.assertGreaterEqual(editor.capture_ended, before)
        editor.capture_ended = 0.0
        cg.GLib.timeout_add(150, lambda: editor.capture_dialog.response(Gtk.ResponseType.CANCEL))
        editor._begin_button_capture("confirm")
        self.assertGreaterEqual(editor.capture_ended, before)

    def test_se_nao_salvou_fica_aberta_como_no_b(self):
        editor = self.open()
        editor.persist_changes = lambda: False
        for _press in range(2):
            editor.toggle_by_shortcut()
            gui_support.pump(400)
            self.assertTrue(self.alive)
        self.assertEqual(self.launched, [], "sem salvar, não abre o Launcher")
        editor.persist_changes = lambda: True
        editor.toggle_by_shortcut()
        self.assertTrue(self.closed())

    def test_editor_de_um_iniciador_fecha_sem_salvar(self):
        typed = []

        def shortcut():
            editor.active_app_dialog.app_dialog_parts["fields"][0].set_text("Outro nome")
            typed.append(1)
            editor.any_window_active = lambda: True
            editor.toggle_by_shortcut()
        editor = cg.Editor(edit_app_index=0)
        self.alive = True
        editor.win.connect("destroy", lambda *_: setattr(self, "alive", False))
        cg.GLib.timeout_add(400, shortcut)
        self.assertTrue(self.closed())
        self.assertEqual(typed, [1])
        self.assertTrue(editor.closed_by_shortcut)
        self.assertEqual(STORE.load()["applications"][0]["name"], "Heroic")


class ConfigPad(ConfigCase):
    def press(self, editor, *codes):
        for code in codes:
            editor.handle_controller_event(key(code))
            gui_support.pump(30)

    def test_atalho_fecha_sem_ativar_o_item_selecionado(self):
        editor = self.open()
        editor.dispatch_navigation = lambda *a: self.fail(f"navegação: {a}")
        self.press(editor, START, SELECT, HOME_BTN)
        self.assertTrue(self.closed())
        gui_support.pump(600)

    def combo_inside(self, editor, open_dialog):
        """O atalho pelos botões do controle, apertados com um diálogo aberto pelo caminho real."""
        seen = []

        def shortcut():
            seen.append(type(editor.active_window()).__name__)
            self.press(editor, START, SELECT, HOME_BTN)
            for code in (START, SELECT, HOME_BTN):
                editor.handle_controller_event(key(code, 0))
        cg.GLib.timeout_add(300, shortcut)
        open_dialog()
        self.assertTrue(self.closed(), "a janela de configurações fecha")
        self.assertNotEqual(seen[0], "ConfigWindow", "o atalho chegou com o diálogo aberto")
        self.assertEqual(len(self.launched), 1, "volta ao Launcher")

    def test_pelo_controle_com_remapear_aberto_volta_ao_launcher(self):
        editor = self.open()
        self.combo_inside(editor, editor.open_remap_dialog)

    def test_pelo_controle_com_a_edicao_de_aplicativo_aberta_volta_ao_launcher(self):
        editor = self.open()
        editor._focus(editor.view, select_tree=True, row_index=0)
        self.combo_inside(editor, editor.edit_app)

    def test_pelo_controle_com_a_confirmacao_aberta_volta_ao_launcher_sem_remover(self):
        editor = self.open()
        names = [app["name"] for app in STORE.load()["applications"]]
        editor._focus(editor.view, select_tree=True, row_index=0)
        self.combo_inside(editor, editor.remove_app_asking)
        self.assertEqual([app["name"] for app in STORE.load()["applications"]], names)

    def test_start_sozinho_continua_ativando(self):
        editor = self.open()
        seen = []
        editor.dispatch_navigation = lambda *a: seen.append(a)
        self.press(editor, START)
        editor.handle_controller_event(key(START, 0))
        gui_support.pump_until(lambda: seen, 1000)
        self.assertEqual(seen, [("activate",)])

    def test_combinacao_livre(self):
        gui_support.write_config(HOME, {**CONFIG, "launcher_pad_combo": [LB, A]})
        editor = self.open()
        editor.dispatch_navigation = lambda *a: self.fail(f"navegação: {a}")
        self.press(editor, LB, A)
        self.assertTrue(self.closed())


class Monitor(unittest.TestCase):
    """Quem decide: a tela do próprio monitor, a de outro processo ou nenhuma (então abre)."""

    def make(self, prompt=None, config_open=False, answered=()):
        launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
        launcher.active_prompt, launcher.last_global_shortcut, launcher.watchers = prompt, 0.0, {}
        self.asked = []
        launcher.offer = lambda *a, **k: self.asked.append("abrir")

        def request(path):
            self.asked.append(Path(path).name)
            return Path(path) in answered
        for name, value in (("config_window_is_open", lambda: config_open), ("request_toggle", request)):
            patcher = mock.patch.object(launcher_monitor, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return launcher

    def prompt(self, active=True):
        prompt = types.SimpleNamespace(closed=False, window=types.SimpleNamespace(is_active=lambda: active))
        prompt.toggle_by_shortcut = lambda: self.asked.append("launcher")
        return prompt

    def test_controle_e_teclado_avisam_o_launcher_do_monitor(self):
        for trigger in (lambda m: m.open_from_global_key("/dev/x", 425),
                        lambda m: m.open_from_global_shortcut("/dev/x", {}, "serial:A")):
            monitor = self.make(self.prompt())
            trigger(monitor)
            self.assertEqual(self.asked, ["launcher"])

    def test_configuracoes_abertas_recebem_o_pedido_e_nada_mais_abre(self):
        for prompt in (None, self.prompt(active=False)):
            monitor = self.make(prompt, config_open=True)
            monitor.open_from_global_shortcut("/dev/x", {}, "serial:A")
            self.assertEqual(self.asked, [paths.config_window_lock_path().name])

    def test_launcher_em_foco_com_o_editor_por_tras_decide_ele_mesmo(self):
        monitor = self.make(self.prompt(active=True), config_open=True)
        monitor.open_from_global_key("/dev/x", 425)
        self.assertEqual(self.asked, ["launcher"])

    def test_launcher_de_outro_processo(self):
        monitor = self.make(answered=(paths.prompt_lock_path(),))
        monitor.open_from_global_shortcut("/dev/x", {}, "serial:A")
        self.assertEqual(self.asked, [paths.prompt_lock_path().name])

    def test_nada_aberto_abre(self):
        monitor = self.make()
        monitor.open_from_global_shortcut("/dev/x", {}, "serial:A")
        self.assertEqual(self.asked[-1], "abrir")


class RealProcesses(unittest.TestCase):
    """Os dois programas de verdade, no Xvfb: recebem o sinal e continuam ou fecham, sem ser mortos por ele."""

    def start(self, module, *args):
        gui_support.write_config(HOME, CONFIG)
        # Nenhum controle real pode ser capturado pelo processo filho, nem por um Launcher que ele abrisse: o das
        # configurações volta ao Launcher pelo atalho, e o início dele é trocado por um processo que "continua rodando".
        code = ("import sys, types, evdev; sys.path.insert(0, sys.argv.pop(1)); evdev.list_devices = lambda *a: [];"
                "from system import instance; instance.start = lambda command: types.SimpleNamespace(poll=lambda: None);"
                f"import {module} as m; sys.argv[0] = 'x'; raise SystemExit(m.main())")
        process = subprocess.Popen([sys.executable, "-c", code, str(gui_support.SRC), *args],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (process.kill(), process.wait()))
        return process

    def toggle_until_closed(self, process, lock):
        """Sem gerenciador de janelas o foco no Xvfb pode faltar: ele é dado à janela com xdotool se houver."""
        deadline = time.monotonic() + 12
        while not open_screen.request_toggle(lock):
            self.assertIsNone(process.poll(), "saiu antes de abrir")
            self.assertLess(time.monotonic(), deadline, "nunca anunciou a tela")
            time.sleep(0.1)
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.5)
            open_screen.request_toggle(lock)
        return process.poll()

    def test_launcher_avulso(self):
        process = self.start("monitor_main", "--open-launcher")
        self.assertEqual(self.toggle_until_closed(process, paths.prompt_lock_path()), 0)

    def test_abrir_pelo_menu_com_uma_tela_aberta_a_traz_de_volta_sem_fechar(self):
        for lock, arguments in ((paths.prompt_lock_path(), ("monitor_main", "--open-launcher")),
                                (paths.config_window_lock_path(), ("config_main",))):
            with self.subTest(arguments[0]):
                process = self.start(*arguments)
                self.assertTrue(gui_support.pump_until(lambda: open_screen.request_raise(lock), 12000), "nunca anunciou a tela")
                self.assertEqual(self.start("monitor_main", "--open-launcher").wait(12), 0)
                self.assertIsNone(process.poll(), "a tela aberta não fecha")
                process.kill()
                process.wait()

    def test_configuracoes(self):
        process = self.start("config_main")
        self.assertEqual(self.toggle_until_closed(process, paths.config_window_lock_path()), 0)

    def test_editor_de_um_iniciador_sai_como_no_cancelar(self):
        """1.0.0: o Launcher por baixo volta (antes, um código próprio o fechava junto)."""
        process = self.start("config_main", "--edit-app-index", "0")
        self.assertEqual(self.toggle_until_closed(process, paths.config_window_lock_path()), 0)
