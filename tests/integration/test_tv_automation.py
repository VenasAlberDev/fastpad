"""A TV LG no serviço: preparar ao conectar, insistir, trazê-la de volta quando religada, dizer se ela mostra o computador, e
ceder ao script antigo.

Nada real: o Muffin, a TV e o preparo são de mentira, e as pastas, temporárias.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import replace

import pytest

import paths
from display_support import laptop, laptop_only, place, state, tv
from fake_muffin import wait_for
from modules import lgtv
from system.displays import muffin, tv_automation
from system.displays.tv_automation import ASKING, AWAY, MUTE, SHOWS, TvAutomation, TvView, published

ALONE, WITH_TV = laptop_only(), laptop_only(tv())
BIG = "3840x2160@60.0"
ON_TV = state(laptop(None), tv(BIG), layout=[place("HDMI-0", BIG, scale=2.0)])
ON = lgtv.Settings(automatic=True, monitor=tv().identity, input=2)


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    for name in ("home", "run"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


class Desk:
    """Os monitores e os preparos pedidos; o tempo anda quando o teste manda."""

    def __init__(self, monkeypatch):
        self.state, self.now, self.reads, self.prepared, self.hold = ALONE, 100.0, 0, [], False
        self.screen, self.outcome, self.looks, self.views, self.closed = lgtv.Look(lgtv.SHOWS), lgtv.DONE, 0, [], 0
        monkeypatch.setattr(tv_automation.muffin, "read", self.read)
        lgtv.save(lgtv.Tv("127.0.0.1", "chave", ("aa:bb:cc:dd:ee:01",)))
        lgtv.save_settings(ON)
        monkeypatch.setattr(lgtv.MODULE, "prepare", self.prepare, raising=False)
        monkeypatch.setattr(lgtv.MODULE, "watch", lambda: self, raising=False)
        self.restart()

    def restart(self):
        self.service = TvAutomation(settle=1.0, poll=5.0, on_change=lambda: self.views.append(self.answer))

    @property
    def answer(self):
        return self.service.view and self.service.view.answer

    def look(self, _tv, _number):
        self.looks += 1
        return self.screen

    def close(self):
        self.closed += 1

    def read(self):
        self.reads += 1
        if self.state is None:
            raise muffin.DisplayError(muffin.UNAVAILABLE, "sem o Muffin")
        return self.state

    def prepare(self, _tv, number, *, cancelled):
        self.prepared.append((number, cancelled))
        if self.hold:
            cancelled.wait(10)
        return lgtv.Result(self.outcome, 0.0, 0)

    def wait(self, seconds=12.0):
        end = self.now + seconds
        while self.now < end:
            self.now += min(self.service.step(self.now), end - self.now)

    def finished(self):
        wait_for(lambda: paths.tv_automation_path().exists())


@pytest.fixture
def desk(monkeypatch):
    made = Desk(monkeypatch)
    yield made
    made.service.stop()


def test_conectar_a_tv_prepara_uma_vez_na_entrada_escolhida(desk):
    desk.wait()
    assert desk.prepared == []
    desk.state = WITH_TV
    desk.wait(60)
    assert [number for number, _cancelled in desk.prepared] == [2]


def test_sessao_que_comeca_com_a_tv_conectada_prepara(desk):
    desk.state = WITH_TV
    desk.wait()
    assert len(desk.prepared) == 1


def test_reiniciar_o_servico_nao_prepara_de_novo(desk):
    desk.state = WITH_TV
    desk.wait()
    desk.finished()
    desk.restart()
    desk.wait()
    assert len(desk.prepared) == 1
    desk.state = ALONE
    desk.wait()
    desk.state = WITH_TV
    desk.wait()
    assert len(desk.prepared) == 2


def test_servico_reiniciado_no_meio_do_preparo_refaz(desk):
    desk.state, desk.hold = WITH_TV, True
    desk.wait()
    wait_for(lambda: desk.prepared)
    desk.service.stop()
    desk.hold = False
    desk.restart()
    desk.wait()
    wait_for(lambda: len(desk.prepared) == 2)


def test_tirar_o_cabo_no_meio_cancela_e_conectar_de_novo_recomeca(desk):
    desk.state, desk.hold = WITH_TV, True
    desk.wait()
    wait_for(lambda: desk.prepared)
    assert not desk.prepared[0][1].is_set()
    desk.state = ALONE
    desk.wait()
    assert desk.prepared[0][1].is_set()
    desk.state = WITH_TV
    desk.wait()
    wait_for(lambda: len(desk.prepared) == 2)
    assert not desk.prepared[1][1].is_set()


def test_cabo_que_oscila_nao_dispara(desk):
    desk.wait()
    for state in (WITH_TV, ALONE) * 5:
        desk.state = state
        desk.wait(0.5)
    desk.wait()
    assert desk.prepared == []


def test_outra_tv_nao_dispara(desk):
    lgtv.save_settings(lgtv.Settings(automatic=True, monitor="XYZ|Outra TV|1"))
    desk.state = WITH_TV
    desk.wait()
    assert desk.prepared == []


def test_desligada_nem_le_os_monitores_e_ligar_a_opcao_nao_conta_como_conectar(desk):
    lgtv.save_settings(lgtv.Settings(automatic=False, monitor=ON.monitor))
    desk.state = WITH_TV
    desk.wait()
    assert (desk.reads, desk.prepared) == (0, [])
    lgtv.save_settings(ON)
    desk.wait()
    assert desk.prepared == []


def test_por_padrao_vem_desligada():
    assert lgtv.load_settings() == lgtv.Settings(automatic=False, monitor="", input=1)


def test_sem_o_muffin_espera(desk):
    desk.state = None
    desk.wait()
    desk.state = WITH_TV
    desk.wait()
    assert len(desk.prepared) == 1


def test_enquanto_o_script_antigo_roda_nada_acontece(desk):
    lock = paths.old_tv_script_lock()
    assert not tv_automation.old_script_active()
    # Como o script: a trava é do processo dele, e o arquivo fica para trás quando ele termina.
    script = subprocess.Popen(["bash", "-c", 'exec 9>"$0"; flock -n 9 && echo ok; read', str(lock)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        assert script.stdout.readline() == b"ok\n"
        desk.state = WITH_TV
        desk.wait()
        assert (desk.prepared, tv_automation.old_script_active()) == ([], True)
    finally:
        script.communicate(b"\n", timeout=10)
    assert lock.exists() and not tv_automation.old_script_active()


# --- o que ela mostra ---------------------------------------------------------------------------------
OFF, SILENT, HOME = lgtv.Look(lgtv.OFF), lgtv.Look(lgtv.SILENT), lgtv.Look(lgtv.OTHER, "com.webos.app.home")
NETFLIX = lgtv.Look(lgtv.OTHER, "netflix")


@pytest.fixture
def showing(desk):
    """A TV conectada, já preparada e em uso como tela."""
    desk.state = laptop_only(tv(BIG))
    desk.wait()
    desk.finished()
    desk.wait(60)
    assert (desk.answer, len(desk.prepared)) == (SHOWS, 1)
    return desk


def test_a_resposta_vem_assim_que_a_tv_conecta_e_sem_ela_nada_se_pergunta(desk):
    assert desk.service.view == TvView(tv().identity, ASKING), "antes da primeira conferência já se sabe quem é vigiada"
    desk.wait()
    assert (desk.answer, desk.looks) == (ASKING, 0)
    desk.state, desk.screen = WITH_TV, SILENT
    desk.service.step(desk.now)
    assert (desk.answer, desk.views[-1]) == (MUTE, MUTE), "pode ser só a rede"
    desk.screen = lgtv.Look(lgtv.SHOWS)
    desk.wait(2)
    assert desk.answer == SHOWS
    desk.state = ALONE
    desk.wait(6)
    assert desk.answer == ASKING


@pytest.mark.parametrize("screen, answer", [(OFF, AWAY), (SILENT, MUTE), (NETFLIX, AWAY)])
def test_uma_falha_so_nao_conta_e_a_segunda_vem_logo(showing, screen, answer):
    showing.screen = screen
    pause = showing.service.step(showing.now)
    assert (showing.answer, pause) == (SHOWS, 1.0)
    showing.service.step(showing.now + pause)
    assert showing.answer == answer


def test_apagada_a_tv_se_cala_e_continua_apagada(showing):
    showing.screen = OFF
    showing.wait()
    showing.screen = SILENT
    showing.wait(60)
    assert showing.answer == AWAY


def test_as_janelas_sabem_o_que_o_servico_sabe(showing):
    assert published() == TvView(tv().identity, SHOWS)
    showing.screen = OFF
    showing.wait()
    assert published() == TvView(tv().identity, AWAY)
    path = paths.tv_view_path()
    path.write_text(path.read_text().replace(str(os.getpid()), "999999999"))
    assert published() is None, "o serviço que escreveu isto já não roda"
    path.write_text("[]")
    assert published() is None


def test_com_telas_a_espera_a_tv_ligada_de_novo_e_trazida_mesmo_com_a_saida_apagada(showing):
    showing.service.awaited = lambda: True
    showing.screen = OFF
    showing.wait()
    showing.state = WITH_TV
    showing.wait(30)
    showing.screen = HOME
    showing.wait()
    assert len(showing.prepared) == 2


def test_falha_passageira_nao_muda_nada(showing):
    before = list(showing.views)
    for screen in (SILENT, lgtv.Look(lgtv.SHOWS)) * 3:
        showing.screen = screen
        showing.now += showing.service.step(showing.now)
    assert (showing.views, len(showing.prepared)) == (before, 1)


def test_calma_depois_de_um_tempo_e_rapida_quando_as_telas_mudam(showing):
    assert showing.service.step(showing.now) == 5.0
    showing.state = ON_TV
    assert showing.service.step(showing.now) == 1.0


def test_chave_recusada_ou_opcao_desligada_ninguem_e_vigiada(showing):
    showing.screen = lgtv.Look(lgtv.DENIED)
    showing.wait(6)
    assert showing.service.view is None
    showing.screen = lgtv.Look(lgtv.SHOWS)
    showing.wait(6)
    lgtv.save_settings(lgtv.Settings(automatic=False, monitor=ON.monitor))
    looks = showing.looks
    showing.wait()
    assert (showing.service.view, showing.looks) == (None, looks) and showing.closed


# --- insistir e trazer de volta -----------------------------------------------------------------------
def settled(desk, count):
    """O preparo roda noutra thread: espera por ele com o tempo do teste parado."""
    assert wait_for(lambda: len(desk.prepared) == count and desk.service._outcome is not None)


def test_preparo_que_nao_chega_recomeca_com_pausas_crescentes_ate_chegar(desk):
    desk.state, desk.screen, desk.outcome = WITH_TV, SILENT, lgtv.TIMEOUT
    desk.wait(3)
    settled(desk, 1)
    desk.wait(25)
    assert len(desk.prepared) == 1
    desk.wait(10)
    settled(desk, 2)
    desk.wait(50)
    assert len(desk.prepared) == 2
    desk.outcome = lgtv.DONE
    desk.wait(15)
    settled(desk, 3)
    desk.wait(600)
    assert len(desk.prepared) == 3
    assert paths.tv_automation_path().exists()


def test_se_ela_chega_por_outro_caminho_para_de_insistir(desk):
    desk.state, desk.screen, desk.outcome = WITH_TV, SILENT, lgtv.TIMEOUT
    desk.wait(3)
    settled(desk, 1)
    desk.screen = lgtv.Look(lgtv.SHOWS)
    desk.wait(600)
    assert len(desk.prepared) == 1


@pytest.mark.parametrize("gone", [OFF, SILENT])
def test_desligada_e_ligada_de_novo_com_o_cabo_volta_ao_computador(showing, gone):
    showing.screen = gone
    showing.wait(120)
    assert len(showing.prepared) == 1, "quem a desligou foi a pessoa"
    showing.screen = HOME
    showing.wait(5)
    settled(showing, 2)


def test_aplicativo_aberto_pela_pessoa_fica(showing):
    showing.screen = NETFLIX
    showing.wait(300)
    showing.screen = SILENT                  # o Wi-Fi falha um instante
    showing.wait(4)
    showing.screen = NETFLIX
    showing.wait(300)
    assert len(showing.prepared) == 1


def test_uma_falha_da_rede_logo_ao_comecar_nao_tira_a_tv_do_aplicativo(showing):
    """O serviço reinicia com a pessoa vendo um aplicativo, e a primeira pergunta se perde no Wi-Fi."""
    showing.finished()
    showing.restart()
    for screen, seconds in ((SILENT, 1), (NETFLIX, 60)):
        showing.screen = screen
        showing.wait(seconds)
    assert len(showing.prepared) == 1


def test_trocar_a_entrada_nas_configuracoes_leva_a_tv_a_ela_uma_vez(showing):
    settled(showing, 1)
    for number in (3, 4):                    # passando pelas opções: só a que fica conta
        lgtv.save_settings(replace(ON, input=number))
        showing.now += showing.service.step(showing.now) / 10
    showing.wait(60)
    assert [number for number, _cancelled in showing.prepared] == [2, 4]


def test_tv_fora_de_uso_como_tela_nao_e_trazida_de_volta(desk):
    desk.state = WITH_TV
    desk.wait()
    desk.finished()
    desk.screen = OFF
    desk.wait(60)
    desk.screen = HOME
    desk.wait(60)
    assert len(desk.prepared) == 1
