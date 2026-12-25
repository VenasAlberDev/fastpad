"""Leitura do programa e do título das janelas (`system/x11_focus.py`), num servidor X isolado."""
import subprocess
import unittest

import gui_support

gui_support.bootstrap()

from system.x11_focus import WindowReader  # noqa: E402
from ui.gtk import Gtk  # noqa: E402


def set_property(target, name, kind, value):
    subprocess.run(["xprop", *target, "-f", name, kind, "-set", name, value], check=True)


class Reader(unittest.TestCase):
    """O Xvfb não tem gerenciador de janelas: o teste escreve as propriedades que ele manteria."""

    def setUp(self):
        self.reader = WindowReader()
        self.addCleanup(self.reader.close)
        self.windows = [self.open_window(title) for title in ("Vídeo ação - YouTube", "Oculta")]

    def open_window(self, title):
        window = Gtk.Window(title=title)
        self.addCleanup(window.destroy)
        window.show_all()
        gui_support.wait_shown(window)
        return window.get_window().get_xid()

    def focus(self, xid):
        set_property(["-root"], "_NET_ACTIVE_WINDOW", "32x", hex(xid))

    def test_programa_e_titulo_da_janela_em_foco(self):
        set_property(["-id", str(self.windows[0])], "WM_CLASS", "8s", "Navegador")
        self.focus(self.windows[0])
        self.assertEqual(self.reader.focused(), ("Navegador", "Vídeo ação - YouTube"))
        self.focus(0)
        self.assertIsNone(self.reader.focused())

    def test_janela_que_ja_fechou_nao_derruba_a_leitura(self):
        self.focus(0x7ffffff)
        self.assertIsNone(self.reader.focused())
        self.focus(self.windows[0])
        self.assertIsNotNone(self.reader.focused())

    def test_lista_so_o_que_aparece_na_barra_de_tarefas(self):
        set_property(["-root"], "_NET_CLIENT_LIST", "32x", ",".join(map(hex, self.windows)))
        self.assertEqual([title for _program, title in self.reader.open_windows()], ["Vídeo ação - YouTube", "Oculta"])
        skip = subprocess.run(["xprop", "-id", str(self.windows[1]), "-f", "_NET_WM_STATE", "32a", "-set",
                               "_NET_WM_STATE", "_NET_WM_STATE_SKIP_TASKBAR"])
        self.assertEqual(skip.returncode, 0)
        self.assertEqual([title for _program, title in self.reader.open_windows()], ["Vídeo ação - YouTube"])

    def test_sem_servidor(self):
        with self.assertRaises(RuntimeError):
            WindowReader(":98765")


if __name__ == "__main__":
    unittest.main()
