"""Listar e comandar janelas de outros programas (`system/window_control.py`), com um gerenciador de janelas real."""
import os
import unittest

import gui_support

gui_support.bootstrap()

import window_support  # noqa: E402
from system import processes  # noqa: E402
from system.window_control import WindowControl  # noqa: E402
from ui.gtk import Gtk  # noqa: E402

wait = gui_support.wait_for


class Control(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.control = WindowControl()
        window_support.start_window_manager(cls.control)

    @classmethod
    def tearDownClass(cls):
        cls.control.close()

    def open(self, title, **options):
        child, xid = window_support.open_window(self.control, title, **options)
        self.addCleanup(child.stop)
        return xid

    def see(self, title):
        return window_support.find(self.control, title)

    def active(self):
        return next(iter(self.control._windows("_NET_ACTIVE_WINDOW")), 0)

    def activate(self, title):
        self.control.activate(self.see(title))
        self.assertTrue(wait(lambda: self.active() == self.see(title).xid), title)

    def test_lista_da_mais_recente_para_a_mais_antiga_sem_as_do_fastpad(self):
        own = Gtk.Window(title="Do próprio FastPad")
        self.addCleanup(own.destroy)
        own.show_all()
        gui_support.wait_shown(own)
        self.open("Primeira")
        self.open("Segunda")
        self.activate("Primeira")
        self.assertTrue(wait(lambda: [w.title for w in self.control.windows()] == ["Primeira", "Segunda"]),
                        [w for w in self.control.windows()])
        self.assertEqual(self.see("Primeira").program, "Programa-de-teste")

    def test_o_servidor_diz_de_que_processo_e_a_janela(self):
        child, xid = window_support.open_window(self.control, "Dono")
        self.addCleanup(child.stop)
        table = processes.process_table()
        self.assertIn(table[self.control.process_of(xid)][0], (os.getpid(), child.pid))
        self.assertIsNone(self.control.process_of(0x7FFFFFF))
        self.control._resources = None              # sem a libxcb-res
        self.addCleanup(self.control._bind)
        self.assertIsNone(self.control.process_of(xid))

    def test_minimizar_vai_para_o_fim_e_ativar_a_traz_de_volta(self):
        self.open("Fica")
        xid = self.open("Vai")
        self.activate("Vai")
        self.control.minimize(xid)
        self.assertTrue(wait(lambda: self.see("Vai").minimized))
        self.assertEqual([w.title for w in self.control.windows()], ["Fica", "Vai"])
        self.activate("Vai")
        self.assertFalse(self.see("Vai").minimized)

    def test_maximizar_restaurar_e_tela_cheia(self):
        xid = self.open("Estados")
        for change, state in ((self.control.set_maximized, "maximized"), (self.control.set_fullscreen, "fullscreen")):
            for enabled in (True, False):
                change(xid, enabled)
                self.assertTrue(wait(lambda: getattr(self.see("Estados"), state) is enabled), (state, enabled))

    def test_posicionar_vale_para_o_que_se_ve_com_a_barra_de_titulo(self):
        xid = self.open("Lugar")
        self.assertGreater(self.control._borders(xid)[2], 0)          # tem barra de título do gerenciador
        for frame in ((0, 0, 700, 900), (500, 300, 640, 480)):
            self.control.place(xid, frame)
            self.assertTrue(wait(lambda: self.control.frame(xid) == frame), self.control.frame(xid))

    def test_subir_nao_da_o_foco(self):
        below = self.open("Embaixo")
        above = self.open("Em cima")
        self.activate("Em cima")
        self.control.bring_up(below)

        def order():
            stack = self.control._windows("_NET_CLIENT_LIST_STACKING")
            return stack.index(below) > stack.index(above)
        self.assertTrue(wait(order))
        self.assertEqual(self.active(), above)

    def test_vai_para_a_janela_de_outra_area_de_trabalho(self):
        self.control._ask(self.control._root, "_NET_NUMBER_OF_DESKTOPS", 3)
        self.assertTrue(wait(lambda: self.control._numbers(self.control._root, "_NET_NUMBER_OF_DESKTOPS") == [3]))
        xid = self.open("Longe")
        self.control._ask(xid, "_NET_WM_DESKTOP", 2, 2)
        self.assertTrue(wait(lambda: self.see("Longe").desktop == 2))
        self.activate("Longe")
        self.assertTrue(wait(lambda: self.control.current_desktop() == 2), self.control.current_desktop())

    def test_fechar_e_pedido_e_quem_recusa_continua(self):
        polite, stubborn = self.open("Aceita"), self.open("Recusa", stubborn=True)
        self.control.close_window(stubborn)
        self.control.close_window(polite)
        self.assertTrue(wait(lambda: not self.control.exists(polite)))
        self.assertTrue(self.control.exists(stubborn))

    def test_janela_que_ja_fechou_nao_derruba_nada(self):
        xid = self.open("Some")
        window = self.see("Some")
        self.control.close_window(xid)
        self.assertTrue(wait(lambda: not self.control.exists(xid)))
        self.assertIsNone(self.control.frame(xid))
        self.assertIsNone(self.control.icon(xid, 32))
        self.control.activate(window)
        self.control.place(xid, (0, 0, 10, 10))
        self.control.minimize(xid)
        self.assertIsInstance(self.control.windows(), list)


class Icon(unittest.TestCase):
    def test_o_menor_que_chega_ao_tamanho_em_rgba(self):
        control = WindowControl()
        self.addCleanup(control.close)
        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.realize()
        xid = window.get_window().get_xid()
        import subprocess
        words = []
        for side, color in ((1, 0x11223344), (2, 0x80AABBCC), (3, 0xFF000000)):
            words += [side, side, *[color] * (side * side)]
        window.get_display().sync()
        subprocess.run(["xprop", "-id", str(xid), "-f", "_NET_WM_ICON", "32c", "-set", "_NET_WM_ICON",
                        ",".join(map(str, words))], check=True)
        self.assertEqual(control.icon(xid, 2), (2, 2, bytes([0xAA, 0xBB, 0xCC, 0x80]) * 4))
        self.assertEqual(control.icon(xid, 99)[:2], (3, 3))


if __name__ == "__main__":
    unittest.main()
