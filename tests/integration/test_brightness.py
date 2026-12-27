"""Brilho pelo serviço de energia do Cinnamon, contra um de mentira num barramento privado."""
from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip("dbus")
if shutil.which("dbus-daemon") is None:
    pytest.skip("dbus-daemon ausente no sistema", allow_module_level=True)

from system import brightness  # noqa: E402

SERVER = textwrap.dedent("""
    import sys, dbus, dbus.service, dbus.mainloop.glib
    from gi.repository import GLib
    SCREEN = "org.cinnamon.SettingsDaemon.Power.Screen"
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)

    class Power(dbus.service.Object):
        value = int(sys.argv[1])

        def check(self):
            if self.value < 0:
                raise dbus.exceptions.DBusException("No usable backlight", name="org.gtk.GDBus.UnmappedGError.Quark._csd.Code0")

        @dbus.service.method(SCREEN, out_signature="u")
        def GetPercentage(self):
            self.check()
            return self.value

        @dbus.service.method(SCREEN, in_signature="u", out_signature="u")
        def SetPercentage(self, value):
            self.check()
            Power.value = int(value)
            return self.value

    name = dbus.service.BusName("org.cinnamon.SettingsDaemon.Power", dbus.SessionBus())
    power = Power(name, "/org/cinnamon/SettingsDaemon/Power")
    print("ready", flush=True)
    GLib.MainLoop().run()
""")


@pytest.fixture
def power(tmp_path, monkeypatch):
    """Inicia o serviço com o brilho pedido (negativo: nenhuma tela ajustável)."""
    daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1",
                               f"--address=unix:path={tmp_path}/bus"], stdout=subprocess.PIPE, text=True)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", daemon.stdout.readline().strip())
    running = [daemon]

    def start(value):
        server = subprocess.Popen([sys.executable, "-c", SERVER, str(value)], stdout=subprocess.PIPE, text=True)
        running.append(server)
        assert server.stdout.readline().strip() == "ready"
    yield start
    for process in reversed(running):
        process.kill()
        process.wait()


def test_le_e_muda(power):
    power(85)
    assert brightness.read() == 85
    assert brightness.write(40) == 40
    assert brightness.read() == 40


def test_aumentar_e_diminuir_param_nos_limites(power):
    power(12)
    assert brightness.down()
    assert brightness.read() == brightness.LOWEST == 5
    brightness.write(95)
    assert brightness.up()
    assert brightness.read() == 100


def test_sem_tela_ajustavel(power):
    power(-1)
    assert (brightness.read(), brightness.write(50), brightness.up()) == (None, None, False)


def test_sem_o_servico_do_cinnamon(power):
    assert (brightness.read(), brightness.write(50), brightness.down()) == (None, None, False)
