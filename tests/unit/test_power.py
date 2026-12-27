"""Ações de energia: a chamada certa em cada serviço, com o D-Bus falso, e a trava que protege o sistema real."""
import importlib
import sys

import dbus
import dbus.bus
import pytest

from system import power


class FakeBus:
    def __init__(self, fails=None):
        self.calls, self.kinds, self.closed, self.fails = [], [], 0, fails

    def __call__(self, kind):
        self.kinds.append(kind)
        return self

    def get_object(self, name, path, introspect):
        bus = self

        class Service:
            def __getattr__(self, method):
                def call(*args, **_options):
                    if bus.fails:
                        raise bus.fails
                    bus.calls.append((name, method, [int(arg) for arg in args]))
                return call
        return Service()

    def close(self):
        self.closed += 1


LOGIND, SESSION = "org.freedesktop.login1", "org.gnome.SessionManager"


@pytest.mark.parametrize("action, kind, call", (
    (power.SUSPEND, dbus.bus.BUS_SYSTEM, (LOGIND, "Suspend", [1])),
    (power.REBOOT, dbus.bus.BUS_SYSTEM, (LOGIND, "Reboot", [1])),
    (power.POWER_OFF, dbus.bus.BUS_SYSTEM, (LOGIND, "PowerOff", [1])),
    (power.LOG_OUT, dbus.bus.BUS_SESSION, (SESSION, "Logout", [1])),
))
def test_cada_acao_chama_o_servico_dela(monkeypatch, action, kind, call):
    monkeypatch.delenv(power.BLOCK_VARIABLE)
    bus = FakeBus()
    power.perform(action, connect=bus)
    assert (bus.kinds, bus.calls, bus.closed) == ([kind], [call], 1)


def test_recusa_vira_o_motivo_e_fecha_a_conexao(monkeypatch):
    monkeypatch.delenv(power.BLOCK_VARIABLE)
    bus = FakeBus(dbus.DBusException("sem permissão", name="org.freedesktop.DBus.Error.AccessDenied"))
    with pytest.raises(RuntimeError, match="sem permissão"):
        power.perform(power.SUSPEND, connect=bus)
    assert bus.closed == 1


@pytest.mark.parametrize("action", power.ACTIONS)
def test_nos_testes_nada_chega_ao_sistema_real(action):
    bus = FakeBus()
    with pytest.raises(RuntimeError, match=power.BLOCK_VARIABLE):
        power.perform(action, connect=bus)
    assert bus.kinds == []


def test_sem_o_python_dbus_so_a_acao_falha(monkeypatch):
    """O pacote é opcional: o Launcher importa este módulo e tem de abrir sem ele."""
    monkeypatch.delenv(power.BLOCK_VARIABLE)
    monkeypatch.setitem(sys.modules, "dbus", None)
    importlib.reload(power)
    with pytest.raises(RuntimeError, match="dbus"):
        power.perform(power.SUSPEND)


def test_acao_desconhecida_e_recusada():
    with pytest.raises(ValueError):
        power.perform("hibernate", connect=FakeBus())
