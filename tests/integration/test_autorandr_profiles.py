"""Perfis do autorandr: listar e guardar o que a pessoa manteve, sem tocar nos dela. Sempre um autorandr de mentira."""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from fake_autorandr import FakeAutorandr
from system.displays import autorandr, service
from system.displays.autorandr import AutorandrError, Profile

SRC = Path(__file__).resolve().parents[2] / "src"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    return tmp_path / "home"


@pytest.fixture
def fake(tmp_path, monkeypatch, home):
    return FakeAutorandr(tmp_path / "autorandr", monkeypatch)


def test_le_a_lista_do_autorandr_como_ele_a_escreve():
    listing = "notebook (detected) (1st match) (current)\nminha tv (detected) (2nd match)\ntvpai\nvelho (blocked)\n\n"
    assert autorandr.parse(listing) == (
        Profile("notebook", True, True), Profile("minha tv", True, False), Profile("tvpai", False, False),
        Profile("velho", False, False))


def test_ausente(monkeypatch, tmp_path, home):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert not autorandr.available()
    with pytest.raises(AutorandrError):
        autorandr.profiles()


def test_lista_os_perfis(fake):
    fake.add("notebook", detected=True, current=True)
    fake.add("tvpai")
    assert autorandr.available()
    assert autorandr.profiles() == (Profile("notebook", True, True), Profile("tvpai", False, False))


def saves(fake):
    return [call[0] for call in fake.calls if call[0].startswith("--save")]


def test_manter_cria_um_perfil_e_da_proxima_vez_o_atualiza(fake):
    fake.add("tvpai")                                # feito para outros monitores
    assert autorandr.keep("LG TV") == ("fastpad-lg-tv", True)
    folder = fake.profiles / "fastpad-lg-tv"
    (folder / "detected").touch()
    (folder / "config").write_text("antes")
    (folder / "postswitch").write_text("#!/bin/sh\n")
    assert autorandr.keep("LG TV") == ("fastpad-lg-tv", True)
    assert ((folder / "config").read_text(), (folder / "postswitch").exists()) == ("agora", True), "os scripts ficam"
    assert autorandr.keep("LG TV Estender") == ("fastpad-lg-tv-estender", True)
    assert (fake.profiles / "tvpai" / "config").read_text() == "antes"


def test_com_o_script_antigo_rodando_nada_e_guardado(fake, monkeypatch):
    """Um perfil nosso passaria à frente do `tvpai`, e o `postswitch` dele, que liga a TV, não rodaria mais."""
    fake.add("tvpai")
    done = threading.Event()
    seen = []
    displays = service.DisplayService(lambda function: function())
    for running, wanted in ((True, None), (False, ("fastpad-lg-tv", True))):
        monkeypatch.setattr(service, "old_script_active", lambda running=running: running)
        done.clear()
        displays.keep_in_profile("LG TV", lambda *result: (seen.append(result), done.set()))
        assert done.wait(10) and seen[-1] == (wanted, "")
        assert len(saves(fake)) == (0 if running else 1)


def test_o_perfil_da_pessoa_igual_ao_que_esta_nas_telas_basta(fake):
    fake.add("tvpai", detected=True, current=True, script="#!/bin/sh\n")
    assert autorandr.keep("LG TV") == ("tvpai", False)
    assert saves(fake) == []


def test_o_ultimo_mantido_vale_mesmo_com_um_perfil_da_pessoa_que_nao_muda(fake):
    folder = fake.add("tvpai", detected=True, script="#!/bin/sh\n")
    assert autorandr.remembered(autorandr.profiles()).name == "tvpai", "sem nada mantido, o dela é a memória"
    for wanted in ("LG TV", "LG TV Estender", "LG TV"):
        name, saved = autorandr.keep(wanted)
        (fake.profiles / name / "detected").touch()
        assert saved and autorandr.remembered(autorandr.profiles()).name == name
    assert [(folder / each).read_text() for each in ("config", "setup", "postswitch")] == ["antes", "antes", "#!/bin/sh\n"]


def test_outra_tv_com_o_mesmo_nome_ganha_outro_perfil():
    away = Profile("fastpad-lg-tv", False, False)
    assert autorandr.own_name("LG TV", (away,)) == "fastpad-lg-tv-2"
    assert autorandr.own_name("LG TV", (away, Profile("fastpad-lg-tv-2", True, True))) == "fastpad-lg-tv-2"
    assert autorandr.own_name("LG TV", (Profile("fastpad-lg-tv-estender", True, True),)) == "fastpad-lg-tv"


def test_falha_do_comando_traz_a_mensagem_dele(fake):
    fake.break_it()
    for act in (autorandr.profiles, lambda: autorandr.keep("x"), lambda: autorandr.save("fastpad-x")):
        with pytest.raises(AutorandrError, match="autorandr quebrado"):
            act()


@pytest.mark.parametrize("name", ["", "tvpai", "fastpad", "fastpad-a/b", "fastpad-a (current)", "fastpad-a\nb", "fastpad-" + "x" * 101])
def test_so_grava_num_perfil_dele_com_um_nome_que_serve(fake, name):
    with pytest.raises(AutorandrError):
        autorandr.save(name)
    assert fake.calls == []


@pytest.mark.parametrize("name", ["", " a", "a/b", "..", "-f", "off", "horizontal", "a (current)", "a\nb", "x" * 101])
def test_nomes_que_o_autorandr_nao_aceita(name):
    assert not autorandr.valid_name(name)


def test_nome_livre_a_partir_do_monitor():
    assert autorandr.free_name("LG TV SSCR2", ()) == "lg-tv-sscr2"
    assert autorandr.free_name("LG TV SSCR2", ("lg-tv-sscr2", "lg-tv-sscr2-2")) == "lg-tv-sscr2-3"
    assert autorandr.valid_name(autorandr.free_name("///", ())) and autorandr.valid_name(autorandr.free_name("off", ()))


def test_fechar_a_janela_logo_depois_de_manter_ainda_grava(fake):
    code = ("from system.displays.service import DisplayService\n"
            "DisplayService(lambda function: function()).keep_in_profile('LG TV', lambda *_done: None)")
    subprocess.run([sys.executable, "-c", code], cwd=SRC, check=True, timeout=30)
    assert saves(fake) == ["--save=fastpad-lg-tv"]


def test_perfil_que_nao_se_aplica_diz_o_motivo_do_autorandr(fake):
    with pytest.raises(AutorandrError, match="^Profile not found$"):
        autorandr.load("sumiu")


def test_perfil_gravado_com_o_crtc_que_agora_e_de_outra_tela_entra(fake):
    """O driver recusa a troca pelo número gravado; de "só notebook" para duplicar, os números sempre trocam."""
    (fake.add("fastpad-lg-tv", detected=True) / "busy-crtc").touch()
    autorandr.load("fastpad-lg-tv")
    assert [each.name for each in autorandr.profiles() if each.current] == ["fastpad-lg-tv"]


def test_aplicar_nao_espera_nem_atrapalha_o_script_que_continua_escrevendo(fake, tmp_path):
    done = tmp_path / "terminou"
    fake.add("tvpai", detected=True, script=f"#!/bin/sh\nsleep 1\necho aviso >&2 && touch '{done}'\n")
    autorandr.load("tvpai")
    assert not done.exists()
    limit = time.monotonic() + 10
    while not done.exists() and time.monotonic() < limit:
        time.sleep(0.05)
    assert done.exists()


def test_nome_sem_letras_latinas_tambem_e_guardado(fake):
    assert autorandr.keep("監視器") == ("fastpad-monitor", True)
    assert saves(fake) == ["--save=fastpad-monitor"]


def test_perfil_que_demora_demais_nao_entra_depois_que_desistiram_dele(fake, monkeypatch):
    fake.add("lento", detected=True)
    program = fake.bin / "autorandr"
    program.write_text(program.read_text().replace('    layout = folder', '    __import__("time").sleep(1.5)\n    layout = folder'))
    monkeypatch.setattr(autorandr, "TIMEOUT_S", 0.5)
    with pytest.raises(AutorandrError):
        autorandr.load("lento")
    time.sleep(2)
    assert not (fake.bin / "current").exists()


def test_diz_quais_telas_o_perfil_acende_sem_aplicar(fake):
    fake.add("tvpai", layout=[[0, 0, 2.0, 0, True, [["HDMI-0", "3840x2160"]]]])
    assert autorandr.lit("tvpai") == {"HDMI-0"}
    assert not any(each.current for each in autorandr.profiles())
    assert autorandr.lit("não existe") == set()


def test_esquecer_apaga_so_os_perfis_do_fastpad(fake):
    fake.add("tvpai")
    fake.add("fastpad-lg-tv")
    fake.add("fastpad-com-script", script="#!/bin/sh\n")
    autorandr.forget_own()
    assert {each.name for each in fake.profiles.iterdir()} == {"tvpai", "fastpad-com-script"}
