"""O que as configurações pedem da TV LG (`tv_service.py`), contra uma TV simulada neste computador."""
from __future__ import annotations

import json
import queue
from dataclasses import replace
from functools import partial

import pytest

from display_support import laptop_only, tv
from fake_lgtv import CODE, KEY, FakeTv
from modules import lgtv, tvs
from system.displays import tv_service
from system.displays.tv_service import TvService


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def fake(monkeypatch):
    made = FakeTv()
    made.pairing = "PIN"
    monkeypatch.setattr(lgtv.MODULE, "pairing", partial(lgtv.Pairing, port=made.tv.port, secure=made.tv.secure, answer=1.0), raising=False)
    yield made
    made.turn_off()


class Window:
    """A thread da janela: as respostas só rodam quando o teste as busca."""

    def __init__(self):
        self.calls, self.got = queue.Queue(), []
        self.service = TvService(self.calls.put)
        self.service.read(laptop_only(tv()))

    def ask(self, method, *args):
        method(*args, lambda *answer: self.got.append(answer))
        self.calls.get(timeout=5)()
        return self.got.pop() if self.got else None


def test_pareia_pelo_codigo(fake):
    window = Window()
    assert window.ask(window.service.start_pairing, fake.tv.host) == (True, "")
    assert window.ask(window.service.finish_pairing, CODE) == ("",)
    assert (window.service.read(laptop_only(tv())).paired, lgtv.known().key) == (True, KEY)


def test_codigo_errado_nao_pareia(fake):
    window = Window()
    window.ask(window.service.start_pairing, fake.tv.host)
    assert window.ask(window.service.finish_pairing, "00000000") == (tv_service.REFUSED,)
    assert not window.service.read(laptop_only(tv())).paired


def test_tv_desligada_nao_responde(fake):
    fake.turn_off()
    window = Window()
    assert window.ask(window.service.start_pairing, fake.tv.host) == (False, tv_service.FAILED)


def test_o_que_foi_cancelado_nao_responde(fake):
    window = Window()
    window.service.start_pairing(fake.tv.host, lambda *answer: window.got.append(answer))
    window.service.cancel()
    window.calls.get(timeout=5)()
    assert window.got == []


def test_procura_sem_rede_diz_o_erro(monkeypatch):
    def broken():
        raise OSError("sem rede")
    monkeypatch.setattr(lgtv.MODULE, "find", broken, raising=False)
    window = Window()
    assert window.ask(window.service.find) == ([], tv_service.FAILED)


def test_copia_a_autorizacao_do_lgtv(home):
    service, screens = Window().service, laptop_only(tv())
    assert (service.read(screens).can_copy, service.copy()) == (False, False)
    path = home / ".config" / "lgtvremote" / "devices.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"devices": {"10.0.0.2": {"client_key": KEY, "name": "Sala"}}}))
    assert (service.read(screens).can_copy, service.copy(), service.read(screens).name) == (True, True, "Sala")


def test_a_escolha_gravada_e_lida_de_volta():
    chosen, service = lgtv.Settings(True, tv().identity, 2), Window().service
    assert (service.save(chosen), service.read(laptop_only(tv())).settings) == ("", chosen)


def test_reconhece_a_tv_e_nao_um_monitor_da_lg():
    monitor = replace(tv(), product="LG ULTRAGEAR", name="LG Electronics 27")
    connected = [tvs.connected(lgtv.MODULE, each.monitors) for each in (laptop_only(tv()), laptop_only(), laptop_only(monitor))]
    assert connected == [tv().identity, "", ""]


def test_sem_telas_conhecidas_e_sem_tv_pareada_nao_ha_o_que_mostrar():
    found = Window().service.read(None)
    assert (found.paired, found.connected, found.settings) == (False, "", lgtv.Settings())
