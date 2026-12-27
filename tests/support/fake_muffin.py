"""Muffin de mentira num `dbus-daemon` privado: nunca a tela real.

Como programa, é o serviço (`fake_muffin.py PASTA`): guarda o conjunto em `PASTA/layout.json` e, em `PASTA/applied.jsonl`, o que
aplicou. `PASTA/orders.json` diz como se comportar: `refuse` (quantas trocas recusar), `delay` (segundos por troca),
`connected` (portas conectadas), `own_scales`
(uma escala em cada tela) e `double` (quantas trocas voltam, logo depois, com a escala dobrada, como no Muffin de verdade). `FakeMuffin` o abre e conversa com ele.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

NAME, OBJECT = "org.cinnamon.Muffin.DisplayConfig", "/org/cinnamon/Muffin/DisplayConfig"
LAPTOP, TV = "eDP-1-1", "HDMI-0"
FAST, SLOW = "1920x1080@144.0", "1920x1080@60.0"
MODES = {LAPTOP: [(FAST, 1920, 1080, 144.0), (SLOW, 1920, 1080, 60.0)],
         TV: [("3840x2160@60.0", 3840, 2160, 60.0), (SLOW, 1920, 1080, 60.0)]}
FIRST_LAYOUT = [[0, 0, 1.0, 0, True, [[LAPTOP, FAST]]]]


def write(folder: Path, name: str, value):
    """De uma vez: o outro processo pode estar lendo."""
    temporary = folder / f".{name}.{os.getpid()}"
    temporary.write_text(json.dumps(value))
    temporary.replace(folder / name)


class FakeMuffin:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self._write("layout.json", FIRST_LAYOUT)
        self.order()
        self._daemon = subprocess.Popen(
            ["dbus-daemon", "--session", "--nofork", "--print-address=1", f"--address=unix:path={folder}/bus"],
            stdout=subprocess.PIPE, text=True)
        self.address = self._daemon.stdout.readline().strip()
        self._service = None
        self.start()

    def start(self):
        env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=self.address)
        self._service = subprocess.Popen([sys.executable, __file__, str(self.folder)], env=env,
                                         stdout=subprocess.PIPE, text=True)
        assert self._service.stdout.readline().strip() == "ready"

    def stop_service(self):
        self._service.kill()
        self._service.wait()

    def close(self):
        self.stop_service()
        self._daemon.kill()
        self._daemon.wait()

    def _write(self, name, value):
        write(self.folder, name, value)

    def order(self, refuse=0, delay=0.0, connected=(LAPTOP, TV), own_scales=False, double=0):
        self._write("orders.json", {"refuse": refuse, "delay": delay, "connected": list(connected),
                                    "own_scales": own_scales, "double": double})

    def plug(self, *connected):
        """Muda as telas conectadas e avisa, como o Muffin."""
        self.order(connected=connected)
        self._service.send_signal(signal.SIGUSR1)

    @property
    def layout(self):
        return json.loads((self.folder / "layout.json").read_text())

    @property
    def applied(self):
        path = self.folder / "applied.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def mode_of(self, connector):
        return next((mode for each in self.layout for name, mode in each[5] if name == connector), None)


def wait_for(condition, seconds=10.0):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if condition():
            return True
        time.sleep(0.02)
    return False


def serve(folder: Path):
    import dbus
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib

    class Refused(dbus.exceptions.DBusException):
        _dbus_error_name = "org.freedesktop.DBus.Error.AccessDenied"

    def load(name):
        return json.loads((folder / name).read_text())

    class Service(dbus.service.Object):
        serial = 1

        @dbus.service.method(NAME, out_signature="ua((ssss)a(siiddada{sv})a{sv})a(iiduba(ssss)a{sv})a{sv}")
        def GetCurrentState(self):
            layout, monitors = load("layout.json"), []
            active = dict(pair for each in layout for pair in each[5])
            for name in load("orders.json")["connected"]:
                modes = []
                for index, (mode, width, height, rate) in enumerate(MODES[name]):
                    extra = {"is-preferred": index == 0} if index == 0 else {}
                    if active.get(name) == mode:
                        extra["is-current"] = True
                    modes.append((mode, width, height, rate, 1.0, [1.0, 2.0], dbus.Dictionary(extra, signature="sv")))
                monitors.append((self.spec(name), modes, dbus.Dictionary(
                    {"is-builtin": name == LAPTOP, "display-name": f"Tela {name}"}, signature="sv")))
            logical = [(x, y, scale, turn, primary, [self.spec(name) for name, _mode in outputs],
                        dbus.Dictionary({}, signature="sv")) for x, y, scale, turn, primary, outputs in layout]
            own = load("orders.json")["own_scales"]
            return self.serial, monitors, logical, dbus.Dictionary(
                {"layout-mode": dbus.UInt32(3)} if own else {"layout-mode": dbus.UInt32(2), "global-scale-required": True}, signature="sv")

        @staticmethod
        def spec(name):
            return name, "VND", f"Produto {name}", "1"

        @dbus.service.method(NAME, in_signature="uua(iiduba(ssa{sv}))a{sv}")
        def ApplyMonitorsConfig(self, serial, method, logical, _extra):
            orders = load("orders.json")
            if int(serial) != self.serial:
                raise Refused("The requested configuration is based on stale information")
            wanted = [[int(x), int(y), float(scale), int(turn), bool(primary), [[str(n), str(m)] for n, m, _e in outs]]
                      for x, y, scale, turn, primary, outs in logical]
            for each in wanted:
                for name, mode in each[5]:
                    if name not in orders["connected"] or mode not in [known[0] for known in MODES[name]]:
                        raise Refused(f"Invalid mode for {name}")
            if orders["refuse"] > 0:
                write(folder, "orders.json", dict(orders, refuse=orders["refuse"] - 1))
                raise Refused("Logical monitors not adjacent")
            if method == 0:
                return
            time.sleep(orders["delay"])
            with open(folder / "applied.jsonl", "a") as stream:
                stream.write(json.dumps([int(method), wanted]) + "\n")
            write(folder, "layout.json", wanted)
            self.changed()
            if orders["double"] > 0:
                write(folder, "orders.json", dict(orders, double=orders["double"] - 1))
                GLib.timeout_add(300, self.double)

        def double(self):
            write(folder, "layout.json", [[x, y, scale * 2, *rest] for x, y, scale, *rest in load("layout.json")])
            self.changed()
            return False

        def changed(self):
            self.serial += 1
            self.MonitorsChanged()

        @dbus.service.signal(NAME)
        def MonitorsChanged(self):
            pass

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    name = dbus.service.BusName(NAME, dbus.SessionBus())
    service = Service(name, OBJECT)

    def plugged():
        service.changed()
        return True
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, plugged)
    print("ready", flush=True)
    GLib.MainLoop().run()


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
