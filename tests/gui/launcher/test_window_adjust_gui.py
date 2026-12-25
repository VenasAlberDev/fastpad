"""O ajuste livre do tamanho e do lugar de uma janela, na tela "Janelas" do Launcher."""
import types
import unittest

import gui_support

gui_support.bootstrap()

from windows_view_support import WindowsViewCase, wait  # noqa: E402

from evdev import ecodes  # noqa: E402
from ui.launcher import windows_view  # noqa: E402


class WindowAdjust(WindowsViewCase):
    def adjust(self, **options):
        dialog = self.open("Livre", **options)
        self.control.place(self.xids["Livre"], (300, 200, 500, 400))
        self.assertTrue(gui_support.wait_for(lambda: self.frame() == (300, 200, 500, 400)))
        self.size = tuple(dialog.window.get_size())
        self.do("adjust")
        self.settled("window-adjust")
        dialog.reader = types.SimpleNamespace(axis_values=lambda: self.axes, stop=lambda: None, grabbed=True,
                                              set_grabbed=lambda enabled: enabled)
        dialog.stop_gamepads = lambda: None
        dialog.window_has_focus = True
        return dialog

    def frame(self):
        return self.control.frame(self.xids["Livre"])

    def test_ajuste_pelo_teclado_e_pelos_analogicos_e_manter(self):
        dialog = self.adjust()
        self.assertTrue(wait(lambda: dialog.window.get_size() == windows_view.STRIP_SIZE), dialog.window.get_size())      # virou uma faixa
        self.key("Right")
        self.key("Down", shift=True)
        nudge = windows_view.NUDGE
        self.assertTrue(wait(lambda: self.frame() == (300 + nudge, 200, 500, 400 + nudge)), self.frame())
        self.axes = {ecodes.ABS_X: 1.0, ecodes.ABS_RX: 1.0}
        self.assertTrue(wait(lambda: self.frame()[0] > 400 and self.frame()[2] > 560), self.frame())
        self.axes = {}
        gui_support.pump(150)
        kept = self.frame()
        self.key("Return")
        self.settled("windows")
        self.assertTrue(wait(lambda: tuple(dialog.window.get_size()) == self.size), dialog.window.get_size())
        self.assertEqual(self.frame(), kept)
        self.assertIsNone(dialog.adjust_source)

    def test_a_janela_anda_em_passos_curtos_e_o_tamanho_muda_menos_vezes(self):
        """Com 27 passos de 36 pixels por segundo, a janela parecia tremer (relato de 2026-12-23)."""
        dialog, sent, frames = self.adjust(), [], []
        dialog.window.add_tick_callback(lambda *_args: frames.append(1) or True)
        gui_support.pump(300)
        ask = dialog._ask_windows

        def spy(name, *arguments):
            if name == "place":
                sent.append(arguments[1])
            return ask(name, *arguments)
        dialog._ask_windows = spy

        def push(axis):
            sent.clear()
            frames.clear()
            before = dialog.adjust_frame
            self.axes = {axis: 1.0}
            gui_support.pump(200)
            self.axes, drawn = {}, len(frames)
            gui_support.pump(100)
            self.assertEqual(self.frame(), tuple(map(round, dialog.adjust_frame)), "o último pedido também chega")
            return sum(dialog.adjust_frame) - sum(before), len(sent), drawn
        travel, moves, drawn = push(ecodes.ABS_X)
        self.assertGreater(travel, 120)
        self.assertGreaterEqual(moves, drawn - 2, "um passo por quadro da tela, seja qual for o ritmo dela")
        travel, resizes, _drawn = push(ecodes.ABS_RX)
        self.assertGreater(travel, 120)
        self.assertLessEqual(resizes, 20, "o programa ajustado redesenha a cada tamanho")

    def test_encolher_ate_o_minimo_do_programa_e_voltar_responde_na_hora(self):
        """O pedido encolhia além do que a janela aceita, e ela resistia na volta (relato de 2026-12-23)."""
        self.adjust(minimum=350)
        for _ in range(10):
            self.key("Up", shift=True)
        gui_support.pump(300)
        smallest = self.frame()
        self.assertGreaterEqual(smallest[3], 350)
        self.assertEqual(smallest[3], round(self.dialog.adjust_frame[3]), "o pedido para onde a janela para")
        self.key("Down", shift=True)
        self.assertTrue(wait(lambda: self.frame()[3] == smallest[3] + windows_view.NUDGE), self.frame())

    def test_a_faixa_redesenha_enquanto_a_janela_anda_e_o_log_diz_o_ritmo(self):
        """Sem redesenhar, o GTK dá 60 passos por segundo também numa tela de 144 Hz (medido em 2026-12-23)."""
        dialog, drawn = self.adjust(), []
        gui_support.pump(300)
        dialog.window.connect("draw", lambda *_args: drawn.append(1) and False)
        gui_support.pump(200)
        self.assertLessEqual(len(drawn), 2, "parada, não gasta quadros")
        drawn.clear()
        self.axes = {ecodes.ABS_X: 0.5}
        self.assertTrue(gui_support.pump_until(lambda: len(dialog.adjust_gaps) >= 10))
        steps, redrawn = len(dialog.adjust_gaps), len(drawn)
        self.axes = {}
        self.assertGreaterEqual(redrawn, steps - 1, "um redesenho por passo, seja qual for a velocidade da máquina")
        with self.assertLogs("fastpad", "INFO") as logs:
            self.key("Return")
            self.settled("windows")
        self.assertRegex("\n".join(logs.output), r"Adjustment pace: \d+ steps, \d+ per second, longest gap \d+ ms")

    def test_o_log_diz_onde_a_janela_parou(self):
        dialog = self.adjust()
        with self.assertLogs("fastpad", "INFO") as logs:
            self.axes = {ecodes.ABS_X: -1.0}
            gui_support.pump(500)
            self.axes = {}
            gui_support.pump(50)
        said = [line for line in logs.output if "stopped at the screen edge (x): (0, 200" in line]
        self.assertEqual(len(said), 1, logs.output)
        self.assertNotIn("does not follow", "\n".join(logs.output))
        ask = dialog._ask_windows
        dialog._ask_windows = lambda name, *rest: None if name == "place" else ask(name, *rest)      # a janela não obedece
        with self.assertLogs("fastpad", "INFO") as logs:
            self.axes = {ecodes.ABS_X: 1.0}
            gui_support.pump(300)
            self.axes = {}
        self.assertEqual(sum("does not follow" in line for line in logs.output), 1, logs.output)

    def test_empurrar_contra_a_borda_e_voltar_responde_na_hora(self):
        """O gerenciador segura a janela na borda, e o pedido seguia para fora da tela (relato de 2026-12-23)."""
        self.adjust()
        nudge = windows_view.NUDGE
        for way, back, axis, step in (("Down", "Up", 1, -nudge), ("Right", "Left", 0, -nudge), ("Left", "Right", 0, nudge)):
            for _ in range(40):
                self.key(way)
            gui_support.pump(300)
            edge = self.frame()
            self.assertEqual(edge, tuple(map(round, self.dialog.adjust_frame)), way)
            self.key(back)
            self.assertTrue(wait(lambda: self.frame()[axis] == edge[axis] + step), (way, edge, self.frame()))

    def test_desfazer_o_ajuste_devolve_o_lugar(self):
        self.adjust()
        self.key("Left")
        self.assertTrue(wait(lambda: self.frame()[0] < 300))
        self.key("Escape")
        self.settled("windows")
        self.assertTrue(wait(lambda: self.frame() == (300, 200, 500, 400)), self.frame())

    def test_desfazer_o_ajuste_da_maximizada_guarda_o_tamanho_normal(self):
        """O lugar de maximizada virava o tamanho normal, e "Restaurar" não encolhia mais a janela."""
        self.window("Cheia")
        xid, normal = self.xids["Cheia"], (300, 200, 500, 400)
        self.control.place(xid, normal)
        self.assertTrue(gui_support.wait_for(lambda: self.control.frame(xid) == normal))
        self.control.set_maximized(xid, True)
        self.assertTrue(gui_support.wait_for(lambda: self.see("Cheia").maximized))
        full = self.control.frame(xid)
        dialog = self.open()
        self.do("adjust")
        self.settled("window-adjust")
        self.assertTrue(wait(lambda: dialog.settle_source is None and self.control.frame(xid) == full), "continua onde estava à vista")
        self.key("Escape")
        self.settled("windows")
        self.assertTrue(wait(lambda: self.see("Cheia").maximized))
        self.control.set_maximized(xid, False)
        self.assertTrue(gui_support.wait_for(lambda: self.control.frame(xid) == normal), self.control.frame(xid))

    def test_janela_que_fecha_no_meio_do_ajuste_volta_a_lista(self):
        dialog = self.adjust()
        self.control.close_window(self.xids["Livre"])
        self.settled("windows")
        self.assertTrue(dialog.windows_empty.get_visible())
        self.assertTrue(wait(lambda: tuple(dialog.window.get_size()) == self.size), dialog.window.get_size())

    def test_sem_foco_os_analogicos_nao_mexem_na_janela(self):
        dialog = self.adjust()
        dialog.window_has_focus = False
        self.axes = {ecodes.ABS_X: 1.0}
        gui_support.pump(200)
        self.assertEqual(self.frame(), (300, 200, 500, 400))


if __name__ == "__main__":
    unittest.main()
