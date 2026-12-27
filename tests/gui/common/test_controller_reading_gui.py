"""Do controle até a ação nas duas telas, com um controle falso (pipe) e o leitor de verdade."""
import threading
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from system import instance  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config  # noqa: E402
from evdev import ecodes  # noqa: E402
from pad_support import PATH, FakePad  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = {**sample_config(), "confirm_before_launch": True, "applications": [
    {"name": name, "command": "/bin/true", "arguments": ""} for name in ("Um", "Dois", "Três", "Quatro")]}
A, DPAD_DOWN = 304, 545
X, Y, RX, RY = ecodes.ABS_X, ecodes.ABS_Y, ecodes.ABS_RX, ecodes.ABS_RY
FULL = 30000


class PadCase(unittest.TestCase):
    def setUp(self):
        self.pads = []

        def open_pad(path):
            self.pads.append(FakePad(path))
            return self.pads[-1]
        patcher = mock.patch("evdev.InputDevice", open_pad)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.actions = []

    @property
    def pad(self):
        return self.pads[-1]

    def record(self, owner, name):
        setattr(owner, name, lambda *args: self.actions.append((name, *args)) and False)

    def after(self, step, ms=160):
        self.actions.clear()
        step()
        gui_support.pump(ms)
        return list(self.actions)

    def record_threads(self, owner):
        """Threads em que o estado do atalho (da tela) é alterado."""
        seen, press = set(), owner.pad_shortcut.press
        owner.pad_shortcut.press = lambda *args: (seen.add(threading.current_thread()), press(*args))[1]
        return seen


class ConfigCase(PadCase):
    def setUp(self):
        super().setUp()
        gui_support.write_config(HOME, CONFIG)
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        self.active = True
        self.e.any_window_active = lambda: self.active
        self.e.nav_path = PATH
        self.record(self.e, "dispatch_navigation")
        self.e.start_controller_navigation()
        gui_support.pump(150)


class ConfigReading(ConfigCase):
    def test_botao_direcional_e_analogico_viram_navegacao(self):
        go = "dispatch_navigation"
        self.assertEqual(self.after(lambda: self.pad.press(A)), [(go, "activate")])
        self.assertEqual(self.after(lambda: self.pad.press(DPAD_DOWN)), [(go, "move", "down")])
        self.assertEqual(self.after(lambda: self.pad.hat(ecodes.ABS_HAT0X, -1)), [(go, "move", "left")])
        self.assertEqual(self.after(lambda: self.pad.hat(ecodes.ABS_HAT0X, 0)), [])
        self.assertEqual(self.after(lambda: self.pad.move(X, FULL)), [(go, "move", "right")])
        self.assertEqual(self.after(lambda: self.pad.move(X, 0)), [])
        self.assertEqual(self.after(lambda: self.pad.move(Y, -FULL)), [(go, "move", "up")])
        self.assertEqual(self.after(lambda: self.pad.move(RX, FULL)), [], "o eixo X direito não navega")

    def test_na_diagonal_so_o_eixo_mais_empurrado_navega(self):
        """Descer com o analógico inclinado também andava para o lado."""
        def tilted():
            self.pad.move(Y, FULL)
            self.pad.move(X, int(FULL * 0.6))
        self.assertEqual(self.after(tilted), [("dispatch_navigation", "move", "down")])

    def test_direcao_segurada_logo_apos_o_centro_vale_sem_novo_evento(self):
        self.after(lambda: self.pad.move(X, FULL))
        got = self.after(lambda: self.pad.send((ecodes.EV_ABS, X, 0), (ecodes.EV_ABS, X, -FULL)), 300)
        self.assertEqual(got, [("dispatch_navigation", "move", "left")])

    def test_analogico_direito_rola_e_para_no_centro(self):
        self.after(lambda: self.pad.move(RY, FULL))
        self.assertGreater(self.e.right_scroll_velocity, 0)
        self.assertEqual(self.after(lambda: self.pad.move(RY, 0)), [])
        self.assertEqual(self.e.right_scroll_velocity, 0)

    def test_sem_foco_libera_a_captura_e_ignora_o_controle(self):
        self.assertTrue(self.pad.grabbed)
        self.active = False
        self.e.on_application_focus_out()
        self.assertEqual(self.after(lambda: gui_support.pump(50)), [])
        self.assertFalse(self.pad.grabbed)
        self.assertEqual(self.after(lambda: (self.pad.press(A), self.pad.move(X, FULL))), [])

    def test_estado_da_tela_so_muda_na_thread_principal(self):
        seen = self.record_threads(self.e)
        self.after(lambda: self.pad.press(A))
        self.assertEqual(seen, {threading.main_thread()})

    def test_foco_pelos_eventos_da_janela_e_dos_dialogos_dela(self):
        """Beta.13: substitui a busca de `connect("focus-in-event", ...)` e de `any_window_active()` no código.
        O foco que passa a um diálogo desta tela mantém a captura; o que sai para outro programa a solta, e a
        volta (pela janela ou por um diálogo) captura de novo."""
        from ui.gtk import Gdk
        from ui.components.dialog import Dialog

        def focus(window, name):
            event = Gdk.Event.new(Gdk.EventType.FOCUS_CHANGE)
            event.focus_change.window = window.get_window()
            window.emit(name, event)
            gui_support.pump(80)
        focus(self.e.win, "focus-out-event")
        self.assertTrue(self.pad.grabbed, "outra janela desta tela está ativa: a captura fica")
        self.active = False
        focus(self.e.win, "focus-out-event")
        self.assertFalse(self.pad.grabbed)
        focus(self.e.win, "focus-in-event")
        self.assertTrue(self.pad.grabbed)
        dialog = Dialog(self.e.win, "Teste", (200, 100), (("OK", 1),), track=self.e._track_navigation_window)
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        gui_support.pump(100)
        focus(dialog, "focus-out-event")
        self.assertFalse(self.pad.grabbed)
        focus(dialog, "focus-in-event")
        self.assertTrue(self.pad.grabbed, "o diálogo também devolve a captura ao receber o foco")

    def test_controle_desconectado_avisa_na_tela(self):
        def broken():
            raise OSError(19, "No such device")
        self.pad.read = broken
        self.after(lambda: self.pad.press(A))
        self.assertIn("Leitura do controle interrompida", self.e.status.get_text())

    def test_fechar_solta_e_fecha_o_controle(self):
        self.e.on_destroy()
        self.assertEqual(self.pad.calls, ["grab", "ungrab", "close"])


class ConfigHandsPadToLauncher(ConfigCase):
    """Ao abrir o Launcher, o configurador entrega o controle; se ele não abrir, pega de volta."""

    def test_entregar_o_controle_nao_avisa_falha_ao_perder_o_foco(self):
        self.e._release_navigation_device()
        self.active = False
        with self.assertNoLogs("fastpad", "WARNING"):
            self.e.on_application_focus_out()
            gui_support.pump(60)

    def test_se_o_launcher_nao_abrir_a_captura_volta(self):
        first = self.pad
        self.e._release_navigation_device()
        self.assertTrue(first.closed)
        process = mock.Mock(poll=lambda: 1)
        with mock.patch.object(instance, "reacquire_config_window_lock"):
            self.e._check_launcher_started(process)
        self.assertIsNot(self.pad, first)
        self.assertTrue(self.pad.grabbed, "sem a captura, os botões chegam também aos outros programas")
        self.assertEqual(self.after(lambda: self.pad.press(A)), [("dispatch_navigation", "activate")])


class LauncherReading(PadCase):
    def setUp(self):
        super().setUp()
        self.d = launcher_window.ControllerDialog(PATH, dict(CONFIG), autostart=False)
        self.addCleanup(lambda: self.d.closed or self.d.close())
        self.d.show()
        gui_support.pump(250)
        self.d.on_window_focus_in()
        for name in ("move_selection", "activate_picker_selection", "handle_axis_transition"):
            self.record(self.d, name)

    def test_botao_direcional_e_analogico_viram_acao(self):
        self.d.selection = 1
        self.assertEqual(self.after(lambda: self.pad.press(A)), [("activate_picker_selection",)])
        self.assertEqual(self.after(lambda: self.pad.press(547)), [("move_selection", 1)])
        self.assertEqual(self.after(lambda: self.pad.hat(ecodes.ABS_HAT0X, -1)), [("move_selection", -1)])
        self.assertEqual(self.after(lambda: self.pad.hat(ecodes.ABS_HAT0X, 0)), [])
        go = "handle_axis_transition"
        self.assertEqual(self.after(lambda: self.pad.move(X, FULL)), [(go, X, 1)])
        self.assertEqual(self.after(lambda: self.pad.move(X, 0)), [(go, X, 0)])
        self.assertEqual(self.after(lambda: self.pad.move(RY, -FULL)), [(go, RY, -1)])

    def test_direcao_segurada_logo_apos_o_centro_vale_sem_novo_evento(self):
        self.after(lambda: self.pad.move(X, FULL))
        got = self.after(lambda: self.pad.send((ecodes.EV_ABS, X, 0), (ecodes.EV_ABS, X, -FULL)), 300)
        self.assertEqual(got, [("handle_axis_transition", X, 0), ("handle_axis_transition", X, -1)])

    def test_diagonal_leva_ao_bluetooth_e_mantem_o_aplicativo(self):
        self.assertGreater(len(self.d.apps), 1)
        for name in ("handle_axis_transition", "move_selection"):
            delattr(self.d, name)           # os métodos de verdade, sem o registro do setUp
        both = [(ecodes.EV_ABS, X, 20000), (ecodes.EV_ABS, Y, -17000)]
        for start in (0, 1):
            for order in (both, both[::-1]):
                self.d.focus_target, self.d.selection = "apps", start
                self.after(lambda: self.pad.send(*order), 250)
                self.assertEqual((self.d.focus_target, self.d.selection), ("bluetooth", start), order)
                self.after(lambda: (self.pad.move(X, 0), self.pad.move(Y, 0)), 250)

    def test_sem_foco_ignora_o_controle_e_com_foco_volta(self):
        self.d.on_window_focus_out()
        self.assertFalse(self.pad.grabbed)
        self.assertEqual(self.after(lambda: (self.pad.press(A), self.pad.move(X, FULL))), [])
        self.pad.move(X, 0)
        gui_support.pump(60)
        self.d.on_window_focus_in()
        self.assertEqual(self.after(lambda: self.pad.press(A)), [("activate_picker_selection",)])

    def test_dois_toques_com_a_tela_ocupada_nao_se_perdem(self):
        """Os dois toques são separados no tempo; a tela demora e só os trata depois."""
        import time
        self.d.selection = 1

        def busy():
            self.pad.press(547)
            time.sleep(0.2)
            self.pad.press(547)
            time.sleep(0.1)
        self.assertEqual(self.after(busy), [("move_selection", 1)] * 2)

    def test_estado_da_tela_so_muda_na_thread_principal(self):
        seen = self.record_threads(self.d)
        self.after(lambda: self.pad.press(A))
        self.assertEqual(seen, {threading.main_thread()})

    def test_parado_ou_segurado_nao_enche_o_log(self):
        """Eram 80 linhas por segundo com o controle parado."""
        with self.assertLogs("fastpad", "DEBUG") as logs:
            self.after(lambda: None, 600)
            self.after(lambda: self.pad.move(X, 18000), 600)
            self.assertIn(("handle_axis_transition", X, 1), self.actions, "segurado além do limite")
        axis = [line for line in logs.output if "eixo" in line.lower()]
        self.assertLessEqual(len(axis), 2)

    def test_fechar_solta_e_fecha_o_controle(self):
        self.d.close()
        self.assertEqual(self.pad.calls[-2:], ["ungrab", "close"])


class LauncherStickDuringTransition(PadCase):
    """Code review: o leitor entrega cada direção uma vez só; se ela chega durante o fade de 160 ms
    entre as telas, não pode se perder (na beta.4 a direção segurada valia assim que a tela aceitava)."""

    def setUp(self):
        super().setUp()
        self.d = launcher_window.ControllerDialog(PATH, dict(CONFIG), autostart=False)
        self.addCleanup(lambda: self.d.closed or self.d.close())
        self.d.show()
        gui_support.pump(250)
        self.d.on_window_focus_in()

    def open_confirmation(self):
        self.d.choose_app(0)
        self.assertTrue(self.d.view_transitioning)

    def settle(self):
        gui_support.pump_until(lambda: self.d.mode == "confirm" and not self.d.view_transitioning, 2000)
        gui_support.pump(150)

    def test_direcao_segurada_durante_a_troca_vale_quando_a_tela_aparece(self):
        self.open_confirmation()
        self.pad.move(X, FULL)
        self.settle()
        self.assertEqual(self.d.selection, 1, "o analógico segurado para a direita chega à segunda opção")

    def test_direcao_solta_durante_a_troca_nao_age_depois(self):
        """A troca só termina quando o teste manda: com a CPU ocupada, o soltar chegava depois dos 160 ms."""
        finish_transition = self.hold_transition()
        self.pad.move(X, FULL)
        self.assertTrue(gui_support.pump_until(lambda: X in self.d.stick_during_transition))
        self.pad.move(X, 0)
        self.assertTrue(gui_support.pump_until(lambda: X not in self.d.stick_during_transition))
        self.assertTrue(self.d.view_transitioning)
        finish_transition()
        self.settle()
        self.assertEqual(self.d.selection, 0)

    def hold_transition(self):
        """Abre a confirmação sem o relógio da troca de tela; devolve o fim da troca."""
        held, timeout_add = [], launcher_window.GLib.timeout_add

        def capture(interval, callback, *args):
            if callback.__name__ == "rebuild":
                held.append(callback)
                return 0
            return timeout_add(interval, callback, *args)
        with mock.patch.object(launcher_window.GLib, "timeout_add", capture):
            self.open_confirmation()
        self.assertEqual(len(held), 1)
        return held[0]
