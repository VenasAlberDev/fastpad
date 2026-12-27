"""A TV LG acompanhando uma troca de telas em prova, e a luz e o volume dela para a aba, contra uma TV simulada."""
from __future__ import annotations

from functools import partial

import pytest

from display_support import laptop, laptop_only, place, state, tv
from fake_lgtv import FakeTv
from fake_muffin import wait_for
from modules import lgtv
from system import sound
from system.displays import tv_levels, tv_trial
from system.displays.tv_levels import TvLevels, paired_tv
from system.displays.tv_trial import TvTrial

HOME, HDMI = "com.webos.app.home", "com.webos.app.hdmi1"
ONLY_TV = (place("HDMI-0", "3840x2160@60.0"),)
ONLY_LAPTOP = (place("eDP-1-1", "1920x1080@144.0"),)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    made = FakeTv()
    monkeypatch.setattr(lgtv.MODULE, "known", lambda: made.tv, raising=False)
    monkeypatch.setattr(tv_trial, "old_script_active", lambda: False)
    lgtv.save_settings(lgtv.Settings(True, tv().identity, 1))
    yield made
    made.turn_off()


def preparing(monkeypatch, wake, **options):
    monkeypatch.setattr(lgtv.MODULE, "prepare", partial(lgtv.prepare, wake=wake, pause=0.02, **options), raising=False)


@pytest.fixture
def trial(fake, monkeypatch):
    preparing(monkeypatch, lambda _tv: fake.turn_on())
    made = TvTrial(limit=2, pause=0.05)
    yield made
    made.end(kept=True)


def test_nao_mantida_volta_ao_que_mostrava(fake, trial):
    fake.app = "netflix"
    ready = []
    assert trial.start(laptop_only(tv()), ONLY_TV, ready.append)
    assert wait_for(lambda: ready == [True]) and fake.app == HDMI, "a troca espera a TV mostrar o computador"
    trial.end(kept=False)
    assert wait_for(lambda: fake.app == "netflix")


def test_ja_na_entrada_ou_apagada_volta_para_a_tela_inicial(fake, trial):
    fake.app = HDMI
    trial.start(laptop_only(tv()), ONLY_TV, lambda _shows: None)
    trial.end(kept=False)
    assert wait_for(lambda: fake.app == HOME)
    fake.app = "netflix"
    fake.turn_off()
    trial.start(laptop_only(tv()), ONLY_TV, lambda _shows: None)
    assert wait_for(lambda: fake.app == HDMI)
    trial.end(kept=False)
    assert wait_for(lambda: fake.app == HOME)


def test_mantida_fica_no_computador_mesmo_respondida_antes_de_a_tv_estar_pronta(fake, trial):
    fake.app, fake.ignored_switches = "netflix", 3
    trial.start(laptop_only(tv()), ONLY_TV, lambda _shows: None)
    trial.end(kept=True)
    assert wait_for(lambda: fake.app == HDMI)


@pytest.mark.parametrize("case", ("fica apagada", "desligado", "script antigo", "outra tela"))
def test_so_mexe_na_tv_que_a_troca_usa(fake, trial, monkeypatch, case):
    before, target = laptop_only(tv()), ONLY_TV
    if case == "fica apagada":
        target = ONLY_LAPTOP
    elif case == "desligado":
        lgtv.save_settings(lgtv.Settings(False, tv().identity, 1))
    elif case == "script antigo":
        monkeypatch.setattr(tv_trial, "old_script_active", lambda: True)
    else:
        lgtv.save_settings(lgtv.Settings(True, "outra", 1))
    assert not trial.start(before, target, lambda _shows: None)
    trial.end(kept=False)
    assert not wait_for(lambda: fake.connections, 0.3)


BOTH = state(laptop(), tv("3840x2160@60.0"), layout=(ONLY_LAPTOP[0], place("HDMI-0", "3840x2160@60.0", x=1920, primary=False)))


def test_a_tv_desligada_com_a_saida_acesa_e_ligada_antes_da_troca(fake, trial):
    """O retorno da lista 1002: em Estender, com a TV desligada, Segunda Tela não a ligava."""
    fake.app = "netflix"
    fake.turn_off()
    ready = []
    assert trial.start(BOTH, ONLY_TV, ready.append)
    assert wait_for(lambda: ready == [True]) and fake.app == HDMI


def test_a_tv_que_ja_mostrava_o_computador_continua_nele_se_a_troca_nao_fica(fake, trial):
    fake.app, ready = HDMI, []
    trial.start(BOTH, ONLY_TV, ready.append)
    assert wait_for(lambda: ready == [True])
    trial.end(kept=False)
    assert not wait_for(lambda: fake.app != HDMI, 0.5)


def test_a_tv_que_nao_responde_avisa_que_nao_mostra(fake, monkeypatch):
    fake.turn_off()
    ready = []
    preparing(monkeypatch, lambda _tv: None, locate=lambda _tv: "")
    made = TvTrial(ready=0.3, limit=0.1, pause=0.05)
    made.start(BOTH, ONLY_TV, ready.append)
    assert wait_for(lambda: ready == [False])
    made.end(kept=True)


def test_interrompida_antes_de_a_tv_ligar_nao_troca_nada(fake, monkeypatch):
    fake.turn_off()
    ready = []
    preparing(monkeypatch, lambda _tv: None, locate=lambda _tv: "")
    made = TvTrial(limit=0.1, pause=0.05)
    made.start(BOTH, ONLY_TV, ready.append)
    made.end(kept=False)
    assert not wait_for(lambda: ready, 0.5)


# --- a luz
@pytest.fixture
def levels(fake):
    made = TvLevels()
    yield made
    made.close()


def test_le_e_muda_a_luz(fake, levels):
    on = tv("3840x2160@60.0")
    assert levels.read(on) == {"tv-light": 96, "tv-volume": sound.Level(21, False)}
    assert levels.write_light(40) and fake.light == 40
    assert fake.connections == 1


def test_muda_o_som_da_tv_e_o_tira_sem_mexer_no_volume(fake, levels):
    assert levels.send_volume(sound.Change(30, False)) and (fake.volume, fake.muted) == (30, False)
    assert levels.send_volume(sound.Change(None, True)) and (fake.volume, fake.muted) == (30, True)
    assert levels.read(tv("3840x2160@60.0"))["tv-volume"] == sound.Level(30, True)


def test_com_a_tela_dela_apagada_nao_ha_luz(fake, levels):
    assert levels.read(tv()) == {"tv-light": None, "tv-volume": None}


def test_tv_desligada_nao_tem_niveis(fake, levels):
    fake.turn_off()
    assert levels.read(tv("3840x2160@60.0")) == {"tv-light": None, "tv-volume": None}
    assert not levels.write_light(40)


def test_so_a_tv_pareada_conta(fake, monkeypatch):
    assert paired_tv(laptop_only(tv())) == tv()
    assert paired_tv(laptop_only()) is None and paired_tv(None) is None
    monkeypatch.setattr(lgtv.MODULE, "known", lambda: None, raising=False)
    assert paired_tv(laptop_only(tv())) is None
