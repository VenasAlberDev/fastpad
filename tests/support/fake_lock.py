"""Um bloqueio do Cinnamon de mentira, num processo próprio: a mesma janela, a mesma árvore e o mesmo D-Bus que a nossa tela usa.

A senha é "certa". Pela entrada padrão recebe `lock`, `refresh N` (outro monitor: janela nova, avisada N s depois), `type X` (teclado físico), `enter`,
`sleep`, `slow N` e `quit`; escreve `pronto` ao poder ser usado, e cada senha conferida.
"""
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

NAME, PATH = "org.cinnamon.ScreenSaver", "/org/cinnamon/ScreenSaver"
INTERFACE = f"""<node><interface name="{NAME}"><method name="GetActive"><arg direction="out" type="b"/></method>
<method name="SimulateUserActivity"/><signal name="ActiveChanged"><arg type="b"/></signal></interface></node>"""


class FakeLock:
    def __init__(self):
        self.window = None
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.bus.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(INTERFACE).interfaces[0], self.called, None, None)
        Gio.bus_own_name_on_connection(self.bus, NAME, Gio.BusNameOwnerFlags.NONE, lambda *_: print("pronto", flush=True), None)
        GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, self.told)

    def called(self, _bus, _sender, _path, _interface, method, _arguments, invocation):
        if method == "SimulateUserActivity" and self.window:
            self.entry.show()
        invocation.return_value(GLib.Variant("(b)", (self.window is not None,)) if method == "GetActive" else None)

    def told(self, source, _condition):
        words = source.readline().split()
        if not words or words[0] == "quit":
            Gtk.main_quit()
            return False
        if words[0] == "type":
            self.entry.insert_text(words[1], self.entry.get_text_length())
        elif words[0] == "enter":
            self.entry.activate()
        elif words[0] == "slow":
            time.sleep(float(words[1]))
        elif words[0] == "sleep":
            self.entry.set_text("")
            self.entry.hide()
        else:
            self.lock(float(words[1]) if words[1:] else 0)
        return True

    def lock(self, late=0):
        old, self.window = self.window, Gtk.Window(type=Gtk.WindowType.POPUP)
        box, row, notes = Gtk.Box(), Gtk.Box(), Gtk.Box()
        self.entry = Gtk.Entry(visibility=False)
        self.entry.connect("activate", self.check)
        row.add(self.entry)
        for _name in ("desbloquear", "trocar"):
            row.add(Gtk.Button())
        self.error = Gtk.Label(label="")
        for label in (Gtk.Label(label=""), self.error, Gtk.Label(label="")):
            notes.add(label)
        for part in (Gtk.Label(label="Teste"), row, notes):
            box.add(part)
        self.window.add(box)
        self.window.set_default_size(1400, 1000)
        self.window.realize()
        self.window.set_title("cinnamon-screensaver-window")
        self.window.show_all()
        if old:
            old.destroy()
        if late:
            GLib.timeout_add(int(late * 1000), lambda: self.tell(True))
        else:
            self.tell(True)

    def tell(self, active):
        self.bus.emit_signal(None, PATH, NAME, "ActiveChanged", GLib.Variant("(b)", (active,)))

    def check(self, _entry):
        text = self.entry.get_text()
        print("senha", text, flush=True)
        self.entry.set_text("")
        self.entry.set_sensitive(False)
        self.error.set_text("")

        def finish():
            if text == "certa":
                window, self.window = self.window, None
                self.tell(False)
                window.destroy()
            else:
                self.entry.set_sensitive(True)
                self.error.set_text("Senha incorreta")
            return False
        GLib.timeout_add(300, finish)


if __name__ == "__main__":
    lock = FakeLock()
    Gtk.main()
