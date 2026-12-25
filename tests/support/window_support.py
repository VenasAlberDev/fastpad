"""Janelas de outro programa e um gerenciador de janelas de verdade no servidor X de teste.

O do Cinnamon (Muffin) ou, sem ele, o Metacity. Mesmo o Muffin roda aqui sem o Cinnamon: o encaixe pelo teclado, por
exemplo, só se confere no desktop real."""
import atexit
import os
import shutil
import subprocess
import sys
import textwrap

import gui_support

PROGRAM = textwrap.dedent("""
    import sys, gi
    from gi.repository import GLib
    GLib.set_prgname("programa-de-teste")           # antes do GTK, que tira daí a classe da janela
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    title, stubborn, minimum = sys.argv[1], sys.argv[2] == "stubborn", int(sys.argv[3])
    window = Gtk.Window(title=title)
    window.set_default_size(420, 300)
    window.set_size_request(minimum or -1, minimum or -1)
    window.connect("delete-event", lambda *_args: stubborn)
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
""")


MANAGERS = (("muffin", "--x11", "--sm-disable"), ("metacity", "--sm-disable", "--no-composite"))


def start_window_manager(control):
    """Sobe o gerenciador e espera ele assumir a tela. `control`: um `WindowControl` aberto no mesmo servidor."""
    argv = next(([shutil.which(name), *options] for name, *options in MANAGERS if shutil.which(name)), None)
    if argv is None:
        gui_support.skip_without_display(gui_support.Skip("nem muffin nem metacity instalado"))
    _start(argv)
    if not gui_support.wait_for(lambda: control._windows("_NET_SUPPORTING_WM_CHECK"), 20):
        raise AssertionError(f"{argv[0]} não assumiu a tela")


def _start(argv):
    child = subprocess.Popen(argv, env={**os.environ, "GSETTINGS_BACKEND": "memory", "LIBGL_ALWAYS_SOFTWARE": "1"}, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, preexec_fn=gui_support._die_with_parent)

    def stop():
        if child.poll() is None:
            child.kill()
        child.wait()
    atexit.register(stop)
    child.stop = stop
    return child


def open_window(control, title, stubborn=False, minimum=0):
    """Abre a janela noutro processo e devolve (processo, xid). `stubborn`: recusa fechar, como quem pergunta se quer salvar.
    `minimum`: a menor largura e altura que o programa aceita."""
    child = _start([sys.executable, "-c", PROGRAM, title, "stubborn" if stubborn else "", str(minimum)])
    if not gui_support.wait_for(lambda: find(control, title), 10):
        raise AssertionError(f"a janela {title!r} não apareceu")
    xid = find(control, title).xid
    kill = child.stop

    def stop():
        """Espera a janela sair da lista: a próxima pode receber o mesmo identificador."""
        kill()
        if not gui_support.wait_for(lambda: not control.exists(xid), 10):
            raise AssertionError(f"a janela {title!r} continua na lista")
    child.stop = stop
    return child, xid


def find(control, title):
    return next((window for window in control.windows() if window.title == title), None)
