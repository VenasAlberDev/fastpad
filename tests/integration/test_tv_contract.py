"""O contrato dos módulos de TV: as mesmas provas para a LG (contra a TV simulada) e para uma TV de outra marca; e o resto do FastPad
funcionando com a outra marca sem saber dela. Nada sai deste computador."""
from __future__ import annotations

import queue
import threading
from dataclasses import replace
from functools import partial

import pytest

from display_support import laptop, laptop_only, place, state, tv
from fake_lgtv import CODE as LG_CODE, FakeTv
from fake_muffin import wait_for
from fake_other_tv import CODE, HOST, OtherTv, other_tv
from modules import lgtv, tvs
from modules.tv_contract import (CANCELLED, DONE, NOT_AUTHORIZED, OFF, OTHER, SHOWS as TV_SHOWS, SILENT, TIMEOUT, Refused, Settings, TvError, TvModule,
                                 Unreachable)
from system import sound
from system.displays import tv_automation, tv_service, tv_trial
from system.displays.tv_automation import SHOWS, TvAutomation
from system.displays.tv_levels import TvLevels, paired_tv
from system.displays.tv_service import TvService
from system.displays.tv_trial import TvTrial

BIG = "3840x2160@60.0"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    for user in (tv_automation, tv_trial):
        monkeypatch.setattr(user, "old_script_active", lambda: False)


class LgStand:
    """A LG de verdade do FastPad, com a TV simulada do outro lado."""
    code, monitor, home, light = LG_CODE, staticmethod(tv), "com.webos.app.home", True

    def __init__(self, monkeypatch):
        self.fake, self.module = FakeTv(), lgtv.MODULE
        self.fake.pairing = "PIN"
        monkeypatch.setattr(self.module, "known", self.known, raising=False)
        monkeypatch.setattr(self.module, "pairing", partial(lgtv.Pairing, port=self.fake.port, secure=False, answer=1.0), raising=False)
        monkeypatch.setattr(self.module, "prepare", partial(
            lgtv.prepare, wake=lambda _tv: self.fake.turn_on(), locate=lambda _tv: "", pause=0.02), raising=False)

    def known(self):
        """A gravada, na porta da simulada: o arquivo não guarda a porta."""
        found = lgtv.known()
        return found and replace(found, port=self.fake.port, secure=False)

    def pair(self):
        lgtv.save(self.fake.tv)

    def show(self, app):
        self.fake.app = app

    def shown(self):
        return self.fake.app

    def turn_off(self):
        self.fake.turn_off()


class OtherStand:
    code, monitor, home, light = CODE, staticmethod(other_tv), "home", False

    def __init__(self, _monkeypatch):
        self.module = OtherTv(paired=False)

    def pair(self):
        self.module.tv = OtherTv().tv

    def show(self, app):
        self.module.shown = app

    def shown(self):
        return self.module.shown

    def turn_off(self):
        self.module.on = False


@pytest.fixture(params=(LgStand, OtherStand), ids=("lg", "outra"))
def stand(request, monkeypatch):
    made = request.param(monkeypatch)
    yield made
    made.turn_off()


# --- o que todo módulo cumpre
def test_diz_quem_e_e_reconhece_so_a_tv_dela(stand):
    module, own = stand.module, stand.monitor()
    assert isinstance(module, TvModule) and module.brand and module.code_length == len(stand.code)
    assert module.recognizes(own.vendor, own.product, own.name)
    assert not any(module.recognizes(each.vendor, each.product, each.name)
                   for each in (laptop(), other_tv() if own == tv() else tv()))


def test_sem_nada_gravado_nao_ha_tv_e_o_preparo_fica_desligado(stand):
    assert stand.module.known() is None and stand.module.load_settings() == Settings()
    assert not stand.module.can_copy() and not stand.module.copy()


def test_a_escolha_gravada_e_lida(stand):
    stand.module.save_settings(Settings(True, "uma", 3))
    assert stand.module.load_settings() == Settings(True, "uma", 3)


def test_pareia_e_passa_a_ser_conhecida(stand):
    pairing = stand.module.pairing("127.0.0.1")
    assert pairing.start() is True
    pairing.finish(stand.code)
    pairing.close()
    assert isinstance(stand.module.known().name, str)


def test_codigo_errado_e_recusado_e_nao_pareia(stand):
    pairing = stand.module.pairing("127.0.0.1")
    pairing.start()
    with pytest.raises(Refused):
        pairing.finish("0" * len(stand.code))
    pairing.close()
    assert stand.module.known() is None


def prepare(stand, number=2, cancelled=None, limit=2.0):
    return stand.module.prepare(stand.module.known(), number, cancelled=cancelled or threading.Event(), limit=limit)


def test_preparar_poe_a_tv_na_entrada_e_a_vigia_confirma(stand):
    stand.pair()
    watch = stand.module.watch()
    stand.show("netflix")
    look = watch.look(stand.module.known(), 2)
    assert (look.state, look.app) == (OTHER, "netflix")
    assert prepare(stand).outcome == DONE
    assert watch.look(stand.module.known(), 2).state == TV_SHOWS
    assert watch.look(stand.module.known(), 1).state == OTHER
    watch.close()
    assert watch.look(stand.module.known(), 2).state == TV_SHOWS, "depois de fechada, recomeça"
    watch.close()


def test_preparar_liga_a_tv_apagada(stand):
    stand.pair()
    stand.turn_off()
    assert prepare(stand).outcome == DONE


def test_preparo_cancelado_diz_que_foi(stand):
    stand.pair()
    stand.turn_off()
    cancelled = threading.Event()
    cancelled.set()
    assert prepare(stand, cancelled=cancelled).outcome == CANCELLED


def test_a_vigia_de_uma_tv_apagada_responde_sem_erro(stand):
    stand.pair()
    stand.turn_off()
    watch = stand.module.watch()
    assert watch.look(stand.module.known(), 1).state in (OFF, SILENT)
    watch.close()


def test_volta_ao_que_mostrava_ou_a_tela_inicial(stand):
    stand.pair()
    stand.show("netflix")
    with stand.module.session(stand.module.known()) as session:
        before = session.elsewhere(1)
        prepare(stand, 1)
        assert session.elsewhere(1) == ""
        session.go_back(before)
        assert stand.shown() == "netflix"
        session.go_back("")
        assert stand.shown() == stand.home


def test_muda_o_volume_e_o_mudo(stand):
    stand.pair()
    with stand.module.session(stand.module.known()) as session:
        session.set_volume(33)
        session.set_muted(True)
        assert (session.volume().percent, session.volume().muted) == (33, True)


def test_a_luz_muda_ou_e_um_erro_do_contrato(stand):
    stand.pair()
    with stand.module.session(stand.module.known()) as session:
        if stand.light:
            session.set_light(40)
            assert session.light() == 40
        else:
            for ask in (session.light, partial(session.set_light, 40)):
                with pytest.raises(TvError):
                    ask()


def test_apagada_os_comandos_dizem_que_nao_responde(stand):
    stand.pair()
    stand.turn_off()
    with stand.module.session(stand.module.known()) as session, pytest.raises(Unreachable):
        session.volume()


# --- qual módulo vale
@pytest.fixture
def other(monkeypatch):
    made = OtherTv()
    monkeypatch.setattr(tvs, "MODULES", (lgtv.MODULE, made))
    return made


def pair_lg(**settings):
    lgtv.save(lgtv.Tv("10.0.0.2", "chave"))
    lgtv.save_settings(Settings(**settings))


def test_sem_tv_pareada_nem_conectada_nao_ha_modulo(other):
    other.tv = None
    assert tvs.paired() is None and tvs.choose((laptop(),)) is None and tvs.automatic((laptop(),)) is None


def test_a_conectada_vence_a_que_so_esta_pareada(other):
    pair_lg()
    assert tvs.paired((laptop(), other_tv())) is other
    assert tvs.paired((laptop(), tv())) is lgtv.MODULE
    assert tvs.paired() is lgtv.MODULE


def test_a_conectada_sem_parear_e_a_das_configuracoes(other):
    pair_lg()
    other.tv = None
    assert tvs.choose((laptop(), other_tv())) is other, "é a que falta parear"
    assert tvs.choose((laptop(), tv(), other_tv(connector="HDMI-1"))) is lgtv.MODULE, "a pareada e conectada vem antes"
    assert tvs.choose((laptop(),)) is lgtv.MODULE


def test_o_preparo_e_o_da_tv_conectada_que_o_tem_ligado(other):
    pair_lg(automatic=True, monitor=tv().identity)
    assert tvs.automatic((laptop(), other_tv())).module is lgtv.MODULE, "na outra ele está desligado"
    other.settings = Settings(True, other_tv().identity, 2)
    assert tvs.automatic((laptop(), other_tv())).module is other
    assert tvs.automatic((laptop(), tv())).module is lgtv.MODULE


# --- o FastPad com a outra marca
ONLY_OTHER = (place("HDMI-0", BIG),)


def test_as_configuracoes_pareiam_a_outra_marca(other):
    other.tv = None
    calls, got = queue.Queue(), []
    service, screens = TvService(calls.put), laptop_only(other_tv())

    def ask(method, *args):
        method(*args, lambda *answer: got.append(answer))
        calls.get(timeout=5)()
        return got.pop()
    found = service.read(screens)
    assert (found.paired, found.brand, found.copy_from, found.code_length, found.connected) == (
        False, "Acme", "", 4, other_tv().identity)
    assert ask(service.find) == ([HOST], "")
    assert ask(service.start_pairing, HOST) == (True, "")
    assert ask(service.finish_pairing, "0000") == (tv_service.REFUSED,)
    assert ask(service.finish_pairing, CODE) == ("",)
    assert service.save(Settings(True, other_tv().identity, 2)) == ""
    found = service.read(screens)
    assert (found.paired, found.name, found.settings.input) == (True, "Acme Sala", 2)
    assert lgtv.known() is None and lgtv.load_settings() == Settings(), "nada foi para a pasta da LG"


def test_as_barras_mudam_o_volume_da_outra_marca_e_nao_ha_luz(other):
    assert paired_tv(laptop_only(other_tv())) == other_tv()
    levels = TvLevels()
    assert levels.read(other_tv(BIG)) == {"tv-light": None, "tv-volume": sound.Level(15, False)}
    assert levels.send_volume(sound.Change(30, False)) and other.level == 30
    assert not levels.write_light(40)
    levels.close()


def test_a_tv_que_recusa_a_chave_ouve_as_barras_uma_vez_so(monkeypatch):
    """Cada pedido faria a pergunta do pareamento aparecer nela de novo."""
    stand = LgStand(monkeypatch)
    stand.pair()
    stand.fake.key, levels = "outra", TvLevels()
    for _reading in range(3):
        assert levels.read(tv(BIG)) == {"tv-light": None, "tv-volume": None}
    assert not levels.write_light(40) and stand.fake.prompts == 1
    lgtv.save(replace(stand.fake.tv, key="outra"))             # pareada de novo
    assert levels.read(tv(BIG))["tv-light"] is not None
    levels.close()
    stand.turn_off()


def test_as_barras_seguem_a_tv_conectada(other):
    """Com duas marcas pareadas, a barra é da que está na tela, e não da primeira da lista."""
    pair_lg()
    levels = TvLevels()
    levels.read(other_tv(BIG))
    assert levels.send_volume(sound.Change(44, False)) and other.level == 44
    levels.close()


def test_a_troca_em_prova_leva_a_outra_marca_e_a_devolve(other):
    other.settings, other.shown = Settings(True, other_tv().identity, 2), "netflix"
    trial, ready = TvTrial(limit=1, pause=0.02), []
    assert trial.start(laptop_only(other_tv()), ONLY_OTHER, ready.append)
    assert wait_for(lambda: ready == [True]) and other.shown == "input-2"
    trial.end(kept=False)
    assert wait_for(lambda: other.shown == "netflix")


@pytest.fixture
def desk(other, monkeypatch):
    """O serviço, com as telas e o relógio na mão do teste."""
    class Desk:
        state, now = laptop_only(), 100.0

        def wait(self, seconds=12.0):
            end = self.now + seconds
            while self.now < end:
                self.now += min(self.service.step(self.now), end - self.now)
    made = Desk()
    monkeypatch.setattr(tv_automation.muffin, "read", lambda: made.state)
    other.settings = Settings(True, other_tv().identity, 2)
    made.service = TvAutomation(settle=1.0, poll=5.0)
    yield made
    made.service.stop()


def on_screen(monitor):
    return state(laptop(None), monitor, layout=[place("HDMI-0", BIG)])


def test_o_servico_prepara_a_outra_marca_ao_conectar(desk, other):
    desk.wait()
    assert other.prepared == []
    desk.state = on_screen(other_tv(BIG))
    desk.wait()
    assert wait_for(lambda: other.shown == "input-2")
    desk.wait()
    assert other.prepared == [2] and (desk.service.view.monitor, desk.service.view.answer) == (other_tv().identity, SHOWS)


def test_trocar_a_tv_por_uma_de_outra_marca_prepara_a_nova(desk, other, monkeypatch):
    """No mesmo cabo, sem passar por "nenhuma TV": o que se sabia de uma não vale para a outra."""
    asked = []
    monkeypatch.setattr(lgtv.MODULE, "prepare", lambda _tv, number, *, cancelled, limit=60.0: (
        asked.append(number), lgtv.Result(NOT_AUTHORIZED, 0.0, 0))[1], raising=False)
    monkeypatch.setattr(lgtv.MODULE, "watch", OtherTv().watch, raising=False)
    pair_lg(automatic=True, monitor=tv().identity, input=1)
    desk.state = on_screen(other_tv(BIG))
    desk.wait()
    assert wait_for(lambda: other.prepared == [2]) and asked == []
    desk.state = on_screen(tv(BIG))
    desk.wait()
    assert wait_for(lambda: asked == [1]) and other.prepared == [2]
    assert desk.service.view.monitor == tv().identity


def test_a_outra_marca_que_nao_liga_avisa_a_prova(other):
    other.settings, other.on, other.wakes = Settings(True, other_tv().identity, 1), False, False
    assert other.prepare(other.tv, 1, cancelled=threading.Event()).outcome == TIMEOUT
    trial, ready = TvTrial(ready=0.1, limit=0.1, pause=0.02), []
    trial.start(laptop_only(other_tv()), ONLY_OTHER, ready.append)
    assert wait_for(lambda: ready == [False])
    trial.end(kept=True)
