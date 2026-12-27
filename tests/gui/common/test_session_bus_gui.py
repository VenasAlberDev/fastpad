"""O barramento da sessão de quem desenvolve fica fora do alcance dos testes, com e sem tela."""
from __future__ import annotations

import os

import gui_support
import pytest

BEFORE = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
gui_support.bootstrap()

from ui.gtk import Gio, GLib  # noqa: E402


def test_nenhum_teste_alcanca_o_barramento_da_sessao_real():
    assert BEFORE and f"/run/user/{os.getuid()}/" not in BEFORE         # o que o conftest deixou, para os testes sem tela
    assert f"/run/user/{os.getuid()}/" not in os.environ["DBUS_SESSION_BUS_ADDRESS"]
    with pytest.raises(GLib.Error):
        Gio.bus_get_sync(Gio.BusType.SESSION, None)
