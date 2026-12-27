"""As regras dos monitores no serviço: assentar, não repetir, aplicar só o que falta e conter os scripts.

Nada real: o Muffin e o autorandr são de mentira, e as pastas, temporárias.
"""
from __future__ import annotations

import shutil
import threading
import time
from dataclasses import replace

import pytest

import paths
from display_support import laptop, laptop_only, place, state, tv
from fake_muffin import LAPTOP, TV, FakeMuffin, wait_for
from system.displays import automation, autorandr, guard, muffin, rules, scales, scripts, tv_screens
from system.displays.automation import DisplayAutomation
from system.displays.automation_rules import CONNECTED, DISCONNECTED, PROFILE, Rule
from system.displays.autorandr import Profile
from system.displays.tv_automation import ASKING, AWAY, MUTE, SHOWS, TvView

TV_ID, LAPTOP_ID = tv().identity, laptop().identity
ALONE = laptop_only()
WITH_TV = laptop_only(tv())
ON_TV = state(laptop(None), tv("3840x2160@60.0"), layout=[place(TV, "3840x2160@60.0", scale=2.0)])
EXTENDED = state(laptop(), tv("3840x2160@60.0"), layout=[
    place(LAPTOP, "1920x1080@144.0"), place(TV, "3840x2160@60.0", x=1920, primary=False)])
DUPLICATED = state(laptop(), tv("1920x1080@60.0"), layout=[
    replace(place(LAPTOP, "1920x1080@144.0"), outputs=((LAPTOP, "1920x1080@144.0"), (TV, "1920x1080@60.0")))])
ON = Rule(CONNECTED, monitor=TV_ID, monitor_name="LG TV", script="tv.sh")
ON_LOAD = Rule(CONNECTED, monitor=TV_ID, monitor_name="LG TV", load="tvpai", script="tv.sh")
OFF_LOAD = Rule(DISCONNECTED, monitor=TV_ID, monitor_name="LG TV", load="notebook")


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    for name in ("home", "run"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


class Desk:
    """As telas, os perfis e o que foi pedido; o tempo anda quando o teste manda."""

    def __init__(self, monkeypatch, rules):
        self.state, self.rules, self.now = ALONE, rules, 100.0
        self.current, self.loaded, self.ran, self.installed = "notebook", [], [], True
        self.names_known, self.placed = ("notebook", "tvpai"), []
        monkeypatch.setattr(automation.muffin, "read", self.read)
        monkeypatch.setattr(automation.muffin, "apply", self.place)
        monkeypatch.setattr(automation.muffin, "settle", lambda *_args: None)
        monkeypatch.setattr(autorandr, "available", lambda: self.installed)
        monkeypatch.setattr(autorandr, "profiles", self.profiles)
        monkeypatch.setattr(autorandr, "load", self.load)
        monkeypatch.setattr(DisplayAutomation, "_start_script", lambda _self, name, env: self.ran.append((name, env)))
        self.paused, self.view, self.lid = False, None, False
        monkeypatch.setattr(autorandr, "lit", lambda name: {TV} if name == "tvpai" else {LAPTOP})
        monkeypatch.setattr(tv_screens, "lid_closed", lambda: self.lid)
        self.start_service()

    def start_service(self):
        self.service = DisplayAutomation(lambda: self.rules, settle=2.0, poll=5.0, load_pause=0.01,
                                         paused=lambda: self.paused, tv=lambda: self.view)

    def tv_says(self, answer):
        self.view = answer and TvView(TV_ID, answer)

    @property
    def lit(self):
        return {name for each in self.state.layout for name in each.connectors}

    def read(self):
        if self.state is None:
            raise muffin.DisplayError(muffin.UNAVAILABLE, "sem o Muffin")
        return self.state

    def profiles(self):
        connected = TV_ID in {each.identity for each in self.state.monitors}
        return tuple(Profile(name, connected == (name == "tvpai"), name == self.current)
                     for name in self.names_known)

    def place(self, layout, _serial):
        self.placed.append(layout)
        self.state = replace(self.state, layout=layout)

    def load(self, name):
        self.loaded.append(name)
        self.current, self.state = name, ON_TV if name == "tvpai" else ALONE

    def show(self, new_state, current=None):
        self.state = new_state
        self.current = self.current if current is None else current

    def wait(self, seconds=12.0):
        end = self.now + seconds
        while self.now < end:
            self.now += min(self.service.step(self.now), 1.0)

    def choose(self, new_state):
        """A pessoa troca as telas pelo FastPad, e mantém."""
        mark = guard.hold()
        self.wait(2)
        self.show(new_state)
        mark.close()

    @property
    def names(self):
        return [name for name, _env in self.ran]


@pytest.fixture
def desk(monkeypatch):
    return lambda *rules: Desk(monkeypatch, rules)


# --- o que dispara ------------------------------------------------------------------------------------
def test_conectar_aplica_o_perfil_e_roda_o_script_uma_vez(desk):
    d = desk(ON_LOAD)
    d.wait()
    assert (d.loaded, d.ran) == ([], [])
    d.show(WITH_TV, "")
    d.wait(60)
    assert d.loaded == ["tvpai"]
    assert d.ran == [("tv.sh", {"FASTPAD_EVENT": "connected", "FASTPAD_MONITOR": "LG TV", "FASTPAD_PROFILE": "tvpai"})]


def test_desconectar_volta_ao_outro_perfil(desk):
    d = desk(ON_LOAD, OFF_LOAD)
    d.show(WITH_TV, "")
    d.wait()
    d.show(ALONE, "")
    d.wait()
    assert d.loaded == ["tvpai", "notebook"]


def test_troca_feita_pelo_proprio_autorandr_nao_e_refeita_mas_o_script_roda(desk):
    d = desk(ON_LOAD)
    d.wait()
    d.show(ON_TV, "tvpai")
    d.wait()
    assert (d.loaded, d.names) == ([], ["tv.sh"])


def test_conexao_que_oscila_e_volta_ao_que_era_nao_dispara(desk):
    d = desk(ON_LOAD)
    d.wait()
    for _ in range(5):
        d.show(WITH_TV)
        d.wait(1.0)
        d.show(ALONE)
        d.wait(1.0)
    d.wait()
    assert (d.loaded, d.ran) == ([], [])


def test_conexao_que_oscila_e_fica_dispara_uma_vez(desk):
    d = desk(ON)
    d.wait()
    for screens in (WITH_TV, ALONE, WITH_TV, ALONE, WITH_TV):
        d.show(screens)
        d.wait(1.0)
    d.wait(30)
    assert d.names == ["tv.sh"]


def test_reiniciar_o_servico_nao_repete_mas_entrar_na_sessao_conta_como_conectar(desk):
    d = desk(ON)
    d.show(WITH_TV)
    d.wait()
    assert d.names == ["tv.sh"], "sessão nova, com a TV já ligada"
    d.start_service()
    d.wait(30)
    assert d.names == ["tv.sh"]
    d.show(ALONE)
    d.start_service()
    d.wait()
    d.show(WITH_TV)
    d.wait()
    assert d.names == ["tv.sh"] * 2, "saiu com o serviço parado e voltou"


def test_queda_no_meio_da_acao_nao_repete(desk, monkeypatch):
    d = desk(ON_LOAD)
    d.show(WITH_TV, "")

    def crash(_name):
        raise RuntimeError("caiu")
    monkeypatch.setattr(autorandr, "load", crash)
    with pytest.raises(RuntimeError):
        d.wait()
    d.start_service()
    d.wait()
    assert d.ran == []


def test_criar_a_primeira_regra_com_a_tv_ligada_nao_a_dispara(desk):
    d = desk()
    d.show(WITH_TV)
    d.wait()
    d.rules = (ON,)
    d.wait()
    assert d.ran == []
    d.show(ALONE)
    d.wait()
    d.show(WITH_TV)
    d.wait()
    assert d.names == ["tv.sh"]


def test_sem_regras_e_sem_o_autorandr_nada_e_lido(desk, monkeypatch):
    d = desk()
    d.installed = False
    monkeypatch.setattr(automation.muffin, "read", lambda: pytest.fail("não era para ler"))
    d.wait()


def test_perfil_ativado_por_qualquer_um_roda_o_script(desk):
    d = desk(Rule(PROFILE, profile="tvpai", script="som.sh"))
    d.wait()
    assert d.ran == []
    d.show(ON_TV, "tvpai")
    d.wait()
    assert d.names == ["som.sh"]
    d.wait(30)
    assert d.names == ["som.sh"]


def test_perfil_aplicado_por_uma_regra_dispara_a_do_perfil(desk):
    d = desk(ON_LOAD, Rule(PROFILE, profile="tvpai", script="som.sh"))
    d.wait()
    d.show(WITH_TV, "notebook")
    d.wait(30)
    assert d.names == ["tv.sh", "som.sh"]


def test_sem_o_autorandr_o_script_roda_do_mesmo_jeito(desk):
    d = desk(ON_LOAD)
    d.installed = False
    d.wait()
    d.show(WITH_TV)
    d.wait()
    assert (d.loaded, d.names) == ([], ["tv.sh"])


def test_perfil_de_outros_monitores_nao_e_aplicado(desk):
    d = desk(Rule(CONNECTED, monitor=TV_ID, load="notebook"))
    d.wait()
    d.show(WITH_TV, "")
    d.wait()
    assert d.loaded == []


def failing(d, monkeypatch, times, meanwhile=lambda: None):
    """O autorandr recusa as primeiras `times` trocas."""
    tried = []

    def load(name):
        tried.append(name)
        if len(tried) <= times:
            meanwhile()
            raise autorandr.AutorandrError("Failed to apply profile")
        d.load(name)
    monkeypatch.setattr(autorandr, "load", load)
    return tried


def test_autorandr_que_falha_uma_vez_e_tentado_de_novo(desk, monkeypatch):
    d = desk(ON_LOAD, OFF_LOAD)
    d.show(WITH_TV, "")
    d.wait()
    tried = failing(d, monkeypatch, 1)
    d.show(ALONE, "")
    d.wait(30)
    assert (tried, d.loaded, d.current) == (["notebook"] * 2, ["tvpai", "notebook"], "notebook")


def test_autorandr_que_sempre_falha_tem_fim_e_o_servico_segue(desk, monkeypatch):
    d = desk(ON_LOAD)
    tried = failing(d, monkeypatch, 99)
    d.wait()
    d.show(WITH_TV, "")
    d.wait(60)
    assert (tried, d.names) == (["tvpai"] * 3, ["tv.sh"])


def test_monitor_que_sai_entre_as_tentativas_encerra_e_vale_a_regra_da_saida(desk, monkeypatch):
    d = desk(ON_LOAD, OFF_LOAD)
    d.wait()
    tried = failing(d, monkeypatch, 1, meanwhile=lambda: d.show(ALONE, ""))
    d.show(WITH_TV, "")
    d.wait(30)
    assert (tried, d.loaded) == (["tvpai", "notebook"], ["notebook"])


def test_os_tres_perfis_do_script_antigo(monkeypatch):
    """Cada TV com o seu perfil, e o do notebook quando qualquer uma sai: o que o `hdmi-tv-watch` fazia."""
    other = replace(tv(), vendor="SAM", product="SAMSUNG", serial="0x00000001")
    wanted = {frozenset({LAPTOP_ID}): "notebook", frozenset({LAPTOP_ID, TV_ID}): "tvpai",
              frozenset({LAPTOP_ID, other.identity}): "tv-alojamento"}
    d = Desk(monkeypatch, tuple(rule for identity, name in ((TV_ID, "tvpai"), (other.identity, "tv-alojamento")) for rule in (
        Rule(CONNECTED, monitor=identity, load=name), Rule(DISCONNECTED, monitor=identity, load="notebook"))))
    monkeypatch.setattr(autorandr, "profiles", lambda: tuple(
        Profile(name, wanted[frozenset(each.identity for each in d.state.monitors)] == name, name == d.current)
        for name in wanted.values()))

    def load(name):
        d.loaded.append(name)
        d.current = name
    monkeypatch.setattr(autorandr, "load", load)
    d.show(WITH_TV, "")                      # a sessão começa com a TV ligada
    for screens in (WITH_TV, ALONE, laptop_only(other), ALONE, WITH_TV, laptop_only(other)):
        d.show(screens, d.current if screens is d.state else "")
        d.wait()
    assert d.loaded == ["tvpai", "notebook", "tv-alojamento", "notebook", "tvpai", "tv-alojamento"]


def test_muffin_que_some_nao_conta_como_desconectar(desk):
    d = desk(OFF_LOAD, ON)
    d.show(WITH_TV)
    d.wait()
    d.ran.clear()
    d.show(None)
    d.wait()
    d.show(WITH_TV)
    d.wait()
    assert (d.loaded, d.ran) == (["tvpai"], []), "só o da chegada, no começo"


# --- a memória, sem regra nenhuma ---------------------------------------------------------------------
JUMPED = state(laptop(None), tv("3840x2160@60.0"), layout=[place(TV, "3840x2160@60.0", scale=2.0)])


def test_sem_regras_cada_conjunto_de_monitores_volta_a_ser_como_era(desk):
    d = desk()
    d.wait()
    assert d.loaded == [], "já está como era"
    for screens in (WITH_TV, ALONE, WITH_TV):
        d.show(screens, "")
        d.wait(30)
    assert d.loaded == ["tvpai", "notebook", "tvpai"]


def test_sessao_que_comeca_diferente_volta_ao_que_era_e_o_servico_reiniciado_nao_mexe(desk):
    d = desk()
    d.show(WITH_TV, "")
    d.wait()
    assert d.loaded == ["tvpai"]
    d.show(WITH_TV, "")
    d.start_service()
    d.wait()
    assert d.loaded == ["tvpai"]


def test_mudanca_com_os_mesmos_monitores_nao_e_desfeita(desk):
    d = desk()
    d.wait()
    d.show(replace(ALONE, layout=(place(LAPTOP, "1920x1080@60.02"),)), "")
    d.wait(60)
    assert (d.loaded, d.placed) == ([], [])


def test_tv_que_cai_por_um_instante_ao_acordar_conta_como_conectar_mas_nao_repete_a_regra(desk):
    d = desk(ON)
    d.show(WITH_TV, "")
    d.wait()
    d.show(ALONE, "")
    d.wait(0.5)
    d.show(JUMPED, "")
    d.wait(30)
    assert (d.loaded, d.names) == (["tvpai", "tvpai"], ["tv.sh"])


def test_sem_perfil_para_os_monitores_quem_decide_e_o_cinnamon(desk):
    d = desk()
    d.names_known = ("notebook",)
    d.wait()
    d.show(WITH_TV, "")
    d.wait(30)
    assert (d.loaded, d.placed) == ([], [])


def test_o_ultimo_guardado_vale_e_nao_os_mais_antigos(desk, monkeypatch):
    d = desk()
    monkeypatch.setattr(autorandr, "profiles", lambda: (
        Profile("fastpad-lg-tv", True, d.current == "fastpad-lg-tv"), Profile("tvpai", True, d.current == "tvpai")))
    d.show(WITH_TV, "tvpai")
    d.wait()
    assert d.loaded == ["fastpad-lg-tv"]


def test_enquanto_outro_programa_cuida_das_telas_nada_muda_e_depois_nada_e_refeito(desk):
    d = desk()
    d.paused = True
    d.show(WITH_TV, "")
    d.wait()
    d.paused = False
    d.wait()
    assert d.loaded == []
    d.show(ALONE, "")
    d.wait()
    assert d.loaded == ["notebook"]


def test_a_escala_volta_com_as_telas(desk):
    big = replace(ON_TV, layout=(place(TV, "3840x2160@60.0", scale=3.0),))
    d = desk()
    d.show(big, "tvpai")
    d.wait()
    d.show(replace(big, layout=(place(TV, "3840x2160@60.0", scale=1.0),)))      # a pessoa escolheu 100%
    d.wait()
    d.show(ALONE, "")
    d.wait()
    d.show(WITH_TV, "")                      # o perfil volta com a escala do Muffin, 200%
    d.wait()
    assert (d.loaded, [each[0].scale for each in d.placed]) == (["notebook", "tvpai"], [1.0])


def test_troca_recusada_e_tentada_de_novo_com_todas_as_telas_ligadas(desk, monkeypatch):
    """O xrandr recusa apagar uma tela e acender outra no mesmo pedido."""
    d = desk()

    def load(name):
        if len([each for each in d.state.monitors if each.connector in {c for p in d.state.layout for c in p.connectors}]) < 2:
            raise autorandr.AutorandrError("Failed to apply profile")
        d.load(name)
    monkeypatch.setattr(autorandr, "load", load)
    d.show(WITH_TV, "")
    d.wait()
    assert (d.loaded, d.current) == (["tvpai"], "tvpai")


def test_enquanto_as_telas_voltam_nenhuma_janela_guarda_a_escala_do_caminho(desk, monkeypatch):
    d, seen = desk(), []

    def load(name):
        seen.append(guard.trial_running())
        d.load(name)
    monkeypatch.setattr(autorandr, "load", load)
    d.show(WITH_TV, "")
    d.wait()
    assert (seen, guard.trial_running()) == ([True], False)


def test_perfil_que_nunca_entra_devolve_as_telas_e_a_escala(desk, monkeypatch):
    """As tentativas ligam todas as telas; sem o perfil, elas voltam a ser como estavam."""
    d = desk()

    def load(_name):
        raise autorandr.AutorandrError("Failed to apply profile")
    monkeypatch.setattr(autorandr, "load", load)
    monkeypatch.setattr(guard.muffin, "read", d.read)
    monkeypatch.setattr(guard.muffin, "apply", d.place)
    for scale in (3.0, 1.0):                 # a pessoa escolheu 100%
        d.show(replace(ON_TV, layout=(place(TV, "3840x2160@60.0", scale=scale),)), "tvpai")
        d.wait()
    d.show(ALONE, "notebook")
    d.wait()
    cinnamon = replace(ON_TV, layout=(place(TV, "3840x2160@60.0", scale=2.0),))
    d.show(cinnamon, "")
    d.wait()
    assert [(each.connectors, each.scale) for each in d.state.layout] == [((TV,), 1.0)]
    assert len(d.placed[0]) == 2


# --- scripts ------------------------------------------------------------------------------------------
def write(name, body, mode=0o755):
    folder = paths.scripts_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(body)
    (folder / name).chmod(mode)
    return folder / name


def test_script_recebe_o_evento_e_a_saida_fica_no_log():
    write("a.sh", '#!/bin/sh\necho "$FASTPAD_EVENT $FASTPAD_MONITOR"\nexit 3\n')
    result = scripts.run("a.sh", {"FASTPAD_EVENT": "connected", "FASTPAD_MONITOR": "LG TV"})
    assert result == scripts.Result(scripts.FAILED, "3")
    assert scripts.output_file("a.sh").read_text() == "connected LG TV\n"


def test_script_sem_a_primeira_linha_roda_e_sem_permissao_diz():
    write("a.sh", "exit 0\n")
    assert scripts.run("a.sh", {}).outcome == scripts.DONE
    write("b.sh", "#!/bin/sh\n", 0o644)
    assert scripts.run("b.sh", {}).outcome == scripts.REFUSED
    assert scripts.run("sumiu.sh", {}).outcome == scripts.MISSING
    assert scripts.run("../a.sh", {}).outcome == scripts.MISSING


def test_script_que_trava_e_encerrado_com_o_que_abriu(tmp_path, monkeypatch):
    monkeypatch.setattr(scripts, "TERM_GRACE_S", 0.3)
    write("a.sh", f"#!/bin/sh\ntrap '' TERM\nsleep 60 &\necho $! > {tmp_path}/pid\nwhile :; do sleep 60; done\n")
    started = time.monotonic()
    assert scripts.run("a.sh", {}, limit=0.6).outcome == scripts.TIMEOUT
    assert time.monotonic() - started < 5
    child = int((tmp_path / "pid").read_text())

    def gone():
        try:
            return open(f"/proc/{child}/stat").read().split()[2] == "Z"
        except OSError:
            return True
    assert wait_for(gone)


def test_uma_copia_por_vez_mesmo_em_outro_processo(tmp_path):
    write("a.sh", f"#!/bin/sh\ntouch {tmp_path}/began\nsleep 1\n")
    thread = threading.Thread(target=scripts.run, args=("a.sh", {}))
    thread.start()
    assert wait_for((tmp_path / "began").exists)
    assert scripts.run("a.sh", {}).outcome == scripts.BUSY
    assert scripts.run("a.sh", {}, wait_turn=5).outcome == scripts.DONE
    thread.join()


def test_script_por_caminho_roda_de_onde_esta(tmp_path):
    folder = tmp_path / "Meus scripts"
    folder.mkdir()
    script = folder / "a.sh"
    script.write_text('#!/bin/sh\necho "$0"\n')
    assert (scripts.problem(str(script)), scripts.run(str(script), {}).outcome) == (scripts.REFUSED, scripts.REFUSED)
    script.chmod(0o755)
    assert (scripts.problem(str(script)), scripts.run(str(script), {}).outcome) == ("", scripts.DONE)
    assert scripts.output_file(str(script)).read_text() == f"{script}\n"
    assert not paths.scripts_dir().exists(), "nada é copiado"
    assert scripts.problem(str(folder)) == scripts.problem(str(folder / "sumiu.sh")) == scripts.MISSING


def test_mesmo_nome_em_pastas_diferentes_nao_divide_o_log_nem_a_trava(tmp_path):
    old = write("a.sh", "#!/bin/sh\n")
    other = tmp_path / "a.sh"
    assert scripts.output_file(str(other)) != scripts.output_file("a.sh")
    assert scripts.output_file(str(old)) == scripts.output_file("a.sh"), "o mesmo arquivo, pelo nome ou pelo caminho"


@pytest.mark.parametrize("text", ["/x/Meus scripts/tv.sh", "  /x/Meus scripts/tv.sh\n", "'/x/Meus scripts/tv.sh'",
                                  '"/x/Meus scripts/tv.sh"', "file:///x/Meus%20scripts/tv.sh"])
def test_caminho_colado_de_varias_formas(text):
    assert scripts.from_text(text) == "/x/Meus scripts/tv.sh"


def test_til_no_caminho(monkeypatch):
    monkeypatch.setenv("HOME", "/casa")
    assert scripts.from_text("~/tv.sh") == "/casa/tv.sh"


def test_evento_no_meio_do_script_roda_depois_e_o_repetido_nao(tmp_path):
    write("a.sh", f'#!/bin/sh\necho "$FASTPAD_EVENT" >> {tmp_path}/ran\nsleep 0.6\n')
    service = DisplayAutomation(lambda: ())
    on, off = {"FASTPAD_EVENT": "on"}, {"FASTPAD_EVENT": "off"}
    service._start_script("a.sh", on)
    service._start_script("a.sh", off)
    service._start_script("a.sh", on)                 # voltou ao que já está rodando: nada a refazer
    assert wait_for(lambda: not service._running)
    service._start_script("a.sh", on)
    service._start_script("a.sh", off)
    assert wait_for(lambda: not service._running)
    assert (tmp_path / "ran").read_text().split() == ["on", "on", "off"]
    assert automation.last_results()["a.sh"]["outcome"] == scripts.DONE


# --- de ponta a ponta, com o aviso do Muffin ----------------------------------------------------------
@pytest.mark.skipif(shutil.which("dbus-daemon") is None, reason="dbus-daemon ausente no sistema")
def test_com_a_thread_e_o_aviso_do_muffin(tmp_path, monkeypatch):
    pytest.importorskip("dbus")
    from gi.repository import GLib
    screen = FakeMuffin(tmp_path / "muffin")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", screen.address)
    try:
        screen.order(connected=(LAPTOP,))
        write("tv.sh", f"#!/bin/sh\ntouch {tmp_path}/feito\n")
        screen.plug(LAPTOP, TV)
        identity = next(each.identity for each in muffin.read().monitors if each.connector == TV)
        screen.plug(LAPTOP)
        rules = (Rule(CONNECTED, monitor=identity, script="tv.sh"),)
        service = DisplayAutomation(lambda: rules, settle=0.3, poll=30.0)       # só o aviso pode acordá-la
        service.start()
        assert wait_for(lambda: paths.display_automation_path().exists())
        screen.plug(LAPTOP, TV)

        def done():
            while GLib.MainContext.default().iteration(False):
                pass
            return (tmp_path / "feito").exists()
        assert wait_for(done)
        service.stop()
    finally:
        screen.close()


# --- o que ainda pode não ficar -----------------------------------------------------------------------
def test_perfil_que_nao_entrou_nao_esconde_o_que_esta_em_uso(desk, monkeypatch):
    """A regra pede um perfil que já não existe, e o próprio autorandr ativou outro com a TV."""
    d = desk(Rule(CONNECTED, monitor=TV_ID, monitor_name="LG TV", load="apagado"), Rule(PROFILE, profile="tvpai", script="som.sh"))
    d.show(WITH_TV, "tvpai")
    d.wait(30)
    assert (d.loaded, d.names) == ([], ["som.sh"])


def test_troca_em_prova_so_conta_se_for_mantida(desk, monkeypatch):
    d = desk(Rule(PROFILE, profile="tvpai", script="som.sh"), Rule(PROFILE, profile="estendido", script="casa.sh"))
    monkeypatch.setattr(autorandr, "profiles", lambda: tuple(       # os dois servem com a TV; o estendido foi o último
        Profile(name, True, name == d.current) for name in ("estendido", "tvpai")))
    d.show(WITH_TV, "estendido")
    d.wait()
    d.ran.clear()
    before = d.state
    mark = guard.hold()
    d.show(ON_TV, "tvpai")
    d.wait()
    d.show(before, "estendido")
    mark.close()
    d.wait()
    assert d.names == [], "as telas voltaram"
    mark = guard.hold()
    d.show(ON_TV, "tvpai")
    d.wait()
    assert d.names == []
    mark.close()
    d.wait()
    assert d.names == ["som.sh"]


# --- a TV LG que ainda não mostra o computador --------------------------------------------------------
BOTH = {LAPTOP, TV}


@pytest.fixture
def dark(desk):
    """Só a TV acesa, sem mostrar o computador, sem regras nem autorandr."""
    d = desk()
    d.installed = False
    d.tv_says(SHOWS)
    d.show(ON_TV)
    d.wait()
    assert (d.lit, d.placed) == ({TV}, [])
    d.tv_says(AWAY)
    return d


def test_o_notebook_acende_ate_a_tv_mostrar_e_o_conjunto_volta(dark):
    dark.wait(30)
    assert (dark.lit, len(dark.placed)) == ({LAPTOP}, 1)
    assert guard.temporary() and not guard.trial_running(), "as janelas não guardam estas telas como escolha"
    dark.tv_says(SHOWS)
    dark.wait(30)
    assert (dark.state.layout, len(dark.placed)) == (ON_TV.layout, 2)
    assert not guard.temporary()


def test_o_que_esperava_a_tv_sobrevive_ao_reinicio_do_servico(dark):
    dark.wait()
    dark.service._screens.forget()           # o processo antigo acaba, e a trava dele com ele
    dark.tv_says(ASKING)
    dark.start_service()
    dark.wait()
    assert dark.lit == {LAPTOP} and guard.temporary()
    dark.tv_says(SHOWS)
    dark.wait()
    assert dark.state.layout == ON_TV.layout


def test_troca_feita_pela_pessoa_enquanto_espera_e_a_que_fica(dark):
    dark.wait()
    dark.choose(EXTENDED)
    dark.wait(20)
    assert (dark.state.layout, len(dark.placed)) == (EXTENDED.layout, 1), "a TV acabou de ser ligada, e ainda acorda"
    dark.wait(30)
    assert dark.lit == {LAPTOP}, "não acordou"
    dark.tv_says(SHOWS)
    dark.wait()
    assert dark.state.layout == EXTENDED.layout


def test_redefinir_encerra_a_espera(dark):
    dark.wait()
    guard.cancel_waiting()
    dark.wait()
    assert not guard.temporary()
    dark.tv_says(SHOWS)
    dark.wait()
    assert (dark.lit, len(dark.placed)) == ({LAPTOP}, 1)
    dark.tv_says(AWAY)
    dark.show(ON_TV)
    dark.wait()
    assert guard.temporary(), "a espera seguinte não nasce cancelada"


def test_apagada_de_novo_antes_da_tv_o_notebook_reacende(dark):
    dark.wait()
    dark.show(ON_TV)                         # o Cinnamon devolve o conjunto que tem guardado
    dark.wait()
    assert (dark.lit, len(dark.placed)) == ({LAPTOP}, 2)


@pytest.mark.parametrize("answer", [ASKING, None])
def test_sem_saber_da_tv_nao_mexe_nas_telas(dark, answer):
    dark.tv_says(answer)
    dark.wait(30)
    assert dark.placed == []


def test_de_tampa_fechada_o_notebook_nao_acende(dark):
    dark.lid = True
    dark.wait(30)
    assert dark.placed == []


def test_so_no_notebook_nada_muda_com_a_tv_apagada(desk):
    d = desk()
    d.tv_says(AWAY)
    d.show(WITH_TV, "")
    d.names_known = ()
    d.wait(30)
    assert (d.placed, d.loaded) == ([], [])


@pytest.fixture(params=["estendidas", "duplicadas"])
def both(desk, request):
    """As duas telas em uso, com a TV mostrando o computador, sem regras nem autorandr."""
    d = desk()
    d.installed = False
    d.tv_says(SHOWS)
    d.wanted = EXTENDED if request.param == "estendidas" else DUPLICATED
    d.show(d.wanted)
    d.wait()
    assert d.placed == []
    return d


def test_apagada_a_tv_fica_so_a_embutida_e_o_conjunto_volta_com_ela(both):
    both.tv_says(AWAY)
    both.wait(30)
    assert (both.lit, len(both.placed)) == ({LAPTOP}, 1)
    assert both.state.layout[0].scale == 1.0, "a escala é a da tela embutida, e não a da TV"
    both.tv_says(SHOWS)
    both.wait(30)
    assert both.state.layout == both.wanted.layout


def test_o_cinnamon_que_acende_so_a_tv_nao_troca_o_conjunto_que_espera(both):
    both.tv_says(AWAY)
    both.wait(30)
    both.show(ON_TV)                         # o que ele tem guardado, ao ver a TV ligar
    both.wait(3)
    both.tv_says(SHOWS)
    both.wait(30)
    assert both.state.layout == both.wanted.layout


def test_a_tv_que_so_se_calou_nao_perde_a_imagem(both):
    both.tv_says(MUTE)
    both.wait(60)
    assert both.placed == []


def test_so_na_tv_e_ela_calada_o_notebook_acende_sem_tirar_a_imagem_dela(dark):
    dark.tv_says(MUTE)
    dark.wait(30)
    assert dark.lit == BOTH


# --- a escala que outro programa perdeu ------------------------------------------------------------------
def scaled(screens, scale):
    return replace(screens, layout=tuple(replace(each, scale=scale) for each in screens.layout))


def test_a_tampa_que_abre_e_perde_a_escala_a_recebe_de_volta(desk):
    d = desk()
    d.show(WITH_TV)
    d.wait()
    d.choose(DUPLICATED)
    d.wait()
    d.show(ON_TV)                            # a tampa fecha
    d.wait()
    d.show(scaled(DUPLICATED, 2.0))          # abre, e o autorandr do sistema aplica o perfil, sem a escala
    d.wait()
    assert (d.state.layout, len(d.placed)) == (DUPLICATED.layout, 1)
    d.wait(60)
    assert len(d.placed) == 1


def test_a_escala_trocada_sozinha_ou_pelo_fastpad_e_da_pessoa(desk):
    d = desk()

    def through_the_tv(scale):
        """Outro programa sai de Duplicar e volta, com esta escala: a que fica."""
        for screens in (ON_TV, scaled(DUPLICATED, scale)):
            d.show(screens)
            d.wait()
        return d.state.layout[0].scale
    d.show(WITH_TV)
    d.wait()
    d.choose(DUPLICATED)
    d.wait()
    d.show(scaled(DUPLICATED, 2.0))
    d.wait()
    assert d.placed == []
    assert through_the_tv(1.0) == 2.0, "a que mudou sozinha foi guardada"
    d.placed.clear()
    for screens in (ON_TV, DUPLICATED):
        d.choose(screens)
        d.wait()
    assert d.placed == []
    assert through_the_tv(2.0) == 1.0, "a escolhida no FastPad foi guardada"


@pytest.mark.parametrize("chosen", [False, True])
def test_a_janela_nao_aprende_a_escala_perdida(chosen):
    learner, wrong = scales.Learner(), scaled(DUPLICATED, 2.0)
    for screens in (DUPLICATED, ON_TV):
        learner.take(screens, True)
    for _reading in range(2):
        learner.take(wrong, True, chosen=chosen)
    assert set(rules.own_scales(wrong).values()) == {2.0}
    assert {scales.load()[key] for key in rules.own_scales(wrong)} == {2.0 if chosen else 1.0}


def test_a_janela_nao_aprende_a_escala_de_uma_troca_desfeita():
    """As telas voltam às de antes, e o Cinnamon lhes põe outra escala."""
    learner = scales.Learner()
    learner.take(DUPLICATED, True)
    learner.undone()
    for _reading in range(2):
        learner.take(scaled(DUPLICATED, 2.0), True)
    assert set(scales.load().values()) == {1.0}
    learner.take(DUPLICATED, True)
    learner.take(scaled(DUPLICATED, 2.0), True)
    assert set(scales.load().values()) == {2.0}, "a mudada depois é da pessoa"


def side_by_side(tv_scale):
    """Estendidas, com uma escala por tela."""
    return state(laptop(), tv("3840x2160@60.0"), same_scale=False, layout_mode=rules.LAYOUT_ENLARGED, layout=[
        place(LAPTOP, "1920x1080@144.0", primary=False), place(TV, "3840x2160@60.0", x=1920 * int(tv_scale), scale=tv_scale)])


TV_4K_KEY = (tv().identity, (3840, 2160))


@pytest.mark.parametrize("chosen", [False, True])
def test_a_escala_que_o_cinnamon_poe_ao_estender_nao_e_da_pessoa_e_a_mantida_ou_mudada_depois_e(chosen):
    """É dela que Estender parte da próxima vez, com uma escala por tela; a da tela sozinha é outra."""
    learner, key = scales.Learner(), TV_4K_KEY
    learner.take(WITH_TV, True)
    for _reading in range(2):
        seen = learner.take(side_by_side(2.0), True, chosen=chosen)
    assert (seen.remembered.get(key), seen.extended.get(key)) == (None, 2.0 if chosen else None)
    assert learner.take(side_by_side(1.0), True).extended[key] == 1.0, "mudada sozinha, nas configurações do Cinnamon"
    assert scales.remember(WITH_TV, learn=False).extended[key] == 1.0
    scales.forget()
    assert scales.remember(WITH_TV, learn=False).extended == {}


def test_a_escala_de_estender_nao_apaga_a_da_tela_sozinha():
    learner = scales.Learner()
    learner.take(ON_TV, True, chosen=True)
    seen = learner.take(side_by_side(1.0), True, chosen=True)
    assert (seen.remembered[TV_4K_KEY], seen.extended[TV_4K_KEY]) == (2.0, 1.0)
    assert not scales.lost(ON_TV) and not scales.lost(side_by_side(1.0))


def test_mantida_em_estender_a_mesma_da_tela_sozinha_continua_a_seguir_essa():
    learner = scales.Learner()
    learner.take(ON_TV, True, chosen=True)
    assert TV_4K_KEY not in learner.take(side_by_side(2.0), True, chosen=True).extended


def test_a_tampa_que_fecha_em_estender_deixa_a_tv_com_a_escala_dela_sozinha(desk):
    """O retorno da lista 1002: a TV sozinha em 200%, Estender em 100%, e a tampa fecha e abre."""
    d = desk()
    d.show(WITH_TV)
    d.wait()
    launcher = scales.Learner()              # a janela, que ouviu "Manter"
    for kept in (ON_TV, side_by_side(1.0)):
        d.choose(kept)
        launcher.take(kept, True, chosen=True)
        d.wait()
    for screens, wrong in ((ON_TV, scaled(ON_TV, 1.0)), (side_by_side(1.0), side_by_side(2.0)), (ON_TV, ON_TV)):
        d.show(wrong)
        d.wait()
        assert d.state.layout == screens.layout


def test_o_muffin_que_recusa_e_tentado_de_novo(dark, monkeypatch):
    refused = []

    def refuse(layout, serial):
        refused.append(layout)
        if len(refused) < 3:
            raise muffin.DisplayError(muffin.REFUSED, "agora não")
        dark.place(layout, serial)
    monkeypatch.setattr(automation.muffin, "apply", refuse)
    monkeypatch.setattr(tv_screens, "PAUSE_S", 0.0)
    dark.wait()
    assert (dark.lit, len(refused)) == ({LAPTOP}, 3)


@pytest.mark.parametrize("answer", [ASKING, AWAY])
def test_o_perfil_que_apaga_o_notebook_espera_a_tv_mas_o_script_da_conexao_roda(desk, answer):
    d = desk(ON_LOAD, Rule(PROFILE, profile="tvpai", script="perfil.sh"))
    d.tv_says(ASKING)
    d.wait()
    d.tv_says(answer)
    d.show(WITH_TV, "")
    d.wait(60)
    assert (d.loaded, d.names, d.lit) == ([], ["tv.sh"], {LAPTOP})
    d.tv_says(SHOWS)
    d.wait(60)
    assert (d.loaded, d.names, d.lit) == (["tvpai"], ["tv.sh", "perfil.sh"], {TV})


def test_ligada_pelo_cinnamon_so_na_tv_o_perfil_volta_quando_ela_mostra(desk):
    d = desk(ON_LOAD)
    d.tv_says(ASKING)
    d.wait()
    d.tv_says(AWAY)
    d.show(ON_TV, "")
    d.wait(60)
    assert (d.loaded, d.lit) == ([], {LAPTOP})
    d.tv_says(SHOWS)
    d.wait(60)
    assert (d.loaded, d.lit) == (["tvpai"], {TV})


def test_o_perfil_das_duas_telas_entra_sem_a_resposta_da_tv_mesmo_com_o_servico_reiniciado(desk, monkeypatch):
    d = desk(ON_LOAD)
    monkeypatch.setattr(autorandr, "lit", lambda _name: {LAPTOP, TV})
    monkeypatch.setattr(autorandr, "load", lambda name: (d.loaded.append(name), d.show(EXTENDED, name)))
    d.tv_says(MUTE)
    d.wait()
    d.show(WITH_TV, "")
    d.wait(10)
    assert d.loaded == [] and guard.temporary()
    d.service._screens.forget()              # o processo antigo acaba, e a trava dele com ele
    d.start_service()
    d.wait(10)
    assert d.loaded == [], "a TV tem o tempo dela para responder"
    d.wait(60)
    assert (d.loaded, guard.temporary()) == (["tvpai"], False)


def test_o_perfil_que_esperava_a_tv_e_nao_entra_devolve_as_telas(desk, monkeypatch):
    d = desk(ON_LOAD)
    d.tv_says(ASKING)
    d.wait()
    d.show(WITH_TV, "")
    d.wait()
    tried = failing(d, monkeypatch, 99)
    d.tv_says(SHOWS)
    d.wait(60)
    assert len(tried) == 3 and any(len({name for each in layout for name in each.connectors}) == 2 for layout in d.placed)
    assert d.state.layout == WITH_TV.layout, "as tentativas tinham ligado todas"


def test_tirar_a_tv_encerra_a_espera(desk):
    d = desk(ON_LOAD, OFF_LOAD)
    d.tv_says(ASKING)
    d.wait()
    d.show(WITH_TV, "")
    d.wait()
    assert guard.temporary()
    d.show(ALONE, "")
    d.wait()
    assert (d.loaded, guard.temporary()) == (["notebook"], False)


def test_a_tampa(tmp_path, monkeypatch):
    monkeypatch.setattr(tv_screens, "LID_STATES", str(tmp_path / "lid"))
    assert not tv_screens.lid_closed()
    (tmp_path / "lid" / "LID0").mkdir(parents=True)
    for text, closed in (("state:      open\n", False), ("state:      closed\n", True)):
        (tmp_path / "lid" / "LID0" / "state").write_text(text)
        assert tv_screens.lid_closed() is closed
