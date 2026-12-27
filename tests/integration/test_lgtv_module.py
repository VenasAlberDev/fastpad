"""O módulo da TV LG contra uma TV simulada neste computador: ligar, trocar a entrada, luz, volume e a autorização."""
from __future__ import annotations

import json
import logging
import stat
import threading
import time
from functools import partial

import pytest

import paths
from fake_lgtv import CODE, KEY, FakeTv
from modules import lgtv
from modules.lgtv import discovery, pairing as pairing_module, wake as wake_module
from modules.lgtv.connection import Connection

QUICK = {"wake_again": 0.3, "pause": 0.02, "limit": 5}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
def make_tv():
    made = []

    def make(**options):
        made.append(FakeTv(**options))
        return made[-1]
    yield make
    for each in made:
        each.turn_off()


# --- o básico, que veio do script: trocar a entrada; sem resposta, ligar e tentar de novo
def test_tv_ligada_troca_para_o_hdmi_1_sem_mandar_ligar(make_tv):
    fake, woken = make_tv(), []
    result = lgtv.prepare(fake.tv, wake=woken.append, **QUICK)
    assert (result.outcome, result.wakes, woken) == (lgtv.DONE, 0, [])
    assert fake.app == "com.webos.app.hdmi1"


def test_tv_desligada_e_ligada_e_depois_trocada(make_tv):
    fake = make_tv(on=False)
    result = lgtv.prepare(fake.tv, wake=fake.turn_on, **QUICK)
    assert (result.outcome, result.wakes) == (lgtv.DONE, 1)
    assert fake.app == "com.webos.app.hdmi1"


def test_repete_o_pedido_de_ligar_enquanto_a_tv_nao_responde(make_tv):
    fake, calls = make_tv(on=False), []

    def wake(_tv):
        calls.append(time.monotonic())
        if len(calls) == 3:
            fake.turn_on()
    result = lgtv.prepare(fake.tv, wake=wake, **QUICK)
    assert (result.outcome, len(calls)) == (lgtv.DONE, 3)
    assert min(later - earlier for earlier, later in zip(calls, calls[1:])) >= 0.3


def test_troca_aceita_sem_efeito_e_pedida_de_novo(make_tv):
    fake = make_tv()
    fake.ignored_switches = 1
    assert lgtv.prepare(fake.tv, wake=lambda _tv: None, **QUICK).outcome == lgtv.DONE
    assert fake.app == "com.webos.app.hdmi1"


def test_erro_passageiro_ao_acordar_nao_encerra_as_tentativas(make_tv):
    fake = make_tv()
    fake.register_errors = 2
    assert lgtv.prepare(fake.tv, wake=lambda _tv: None, **QUICK).outcome == lgtv.DONE


def test_tv_em_espera_que_ainda_responde_e_ligada(make_tv):
    fake = make_tv()
    fake.state = "Active Standby"

    def wake(_tv):
        fake.state = "Active"
    result = lgtv.prepare(fake.tv, wake=wake, **QUICK)
    assert (result.outcome, result.wakes) == (lgtv.DONE, 1)


def test_tv_que_esta_apagando_nao_conta_como_pronta(make_tv):
    """Medido na de verdade: por 4 s ela diz "Active" e HDMI 1, e em seguida apaga."""
    fake = make_tv()
    fake.app, fake.processing = "com.webos.app.hdmi1", "Request Power Off Logo"

    def wake(_tv):
        fake.processing = ""
    result = lgtv.prepare(fake.tv, wake=wake, **QUICK)
    assert (result.outcome, result.wakes) == (lgtv.DONE, 1)


def test_volta_para_o_que_a_tv_mostrava(make_tv):
    fake = make_tv()
    with lgtv.Session(fake.tv) as session:
        before = session.app()
        session.switch_input(2)
        session.show(before)
        assert session.app() == before == "com.webos.app.home"


def test_tv_que_aceita_a_conexao_e_nao_responde_continua_recebendo_o_pedido_de_ligar(make_tv):
    """É o que ela faz por uns dez segundos depois de apagar: esperar a resposta não pode segurar o pedido seguinte."""
    fake, connections = make_tv(), []
    fake.silent = True

    def wake(_tv):
        connections.append(fake.connections)
        fake.silent = len(connections) < 5
    result = lgtv.prepare(fake.tv, wake=wake, wake_again=0.1, pause=0.02, limit=10,
                          open_session=lambda tv: lgtv.Session(tv, partial(Connection, answer=1.0)))
    assert result.outcome == lgtv.DONE
    assert connections.count(2) >= 3, "vários pedidos durante uma espera só"


def test_depois_de_pronta_a_tv_nao_recebe_mais_pedidos_de_ligar(make_tv):
    fake, calls = make_tv(on=False), []

    def wake(_tv):
        calls.append(1)
        fake.turn_on()
    lgtv.prepare(fake.tv, wake=wake, wake_again=0.1, pause=0.02, limit=5)
    sent = len(calls)
    time.sleep(0.4)
    assert len(calls) == sent


def test_tv_que_nao_diz_se_esta_ligada_funciona(make_tv):
    fake = make_tv()
    fake.state = None
    assert lgtv.prepare(fake.tv, wake=lambda _tv: None, **QUICK).outcome == lgtv.DONE


def test_desiste_no_limite(make_tv):
    started = time.monotonic()
    result = lgtv.prepare(make_tv(on=False).tv, wake=lambda _tv: None, **{**QUICK, "limit": 0.5})
    assert result.outcome == lgtv.TIMEOUT
    assert time.monotonic() - started < 3


def test_cabo_tirado_no_meio_interrompe(make_tv):
    cancelled = threading.Event()
    result = lgtv.prepare(make_tv(on=False).tv, wake=lambda _tv: cancelled.set(), cancelled=cancelled, **QUICK)
    assert (result.outcome, result.wakes) == (lgtv.CANCELLED, 1)


def test_chave_recusada_para_na_primeira_e_nao_enche_a_tv_de_pedidos(make_tv):
    fake, woken = make_tv(), []
    fake.key = "outra"
    assert lgtv.prepare(fake.tv, wake=woken.append, **QUICK).outcome == lgtv.NOT_AUTHORIZED
    assert (fake.prompts, woken) == (1, [])


# --- luz e volume
@pytest.mark.parametrize("text_levels", (False, True))
def test_le_e_muda_a_luz_e_o_volume_numa_conexao_so(make_tv, text_levels):
    fake = make_tv()
    fake.text_levels = text_levels
    with lgtv.Session(fake.tv) as session:
        assert session.light() == 96
        session.set_light(40)
        assert session.light() == 40
        assert session.volume() == lgtv.Volume(21, False, True)
        session.set_volume(35)
        session.set_muted(True)
        assert session.volume() == lgtv.Volume(35, True, True)
    assert fake.connections == 1


def test_nivel_fora_da_faixa_e_limitado(make_tv):
    fake = make_tv()
    with lgtv.Session(fake.tv) as session:
        session.set_light(140)
        session.set_volume(-3)
    assert (fake.light, fake.volume) == (100, 0)


def test_volume_de_uma_soundbar_nao_e_ajustavel(make_tv):
    fake = make_tv()
    fake.sound_output = "external_arc"
    with lgtv.Session(fake.tv) as session:
        assert not session.volume().adjustable


def test_conexao_que_caiu_parada_e_reaberta(make_tv):
    fake = make_tv()
    with lgtv.Session(fake.tv) as session:
        session.light()
        fake.hang_up()
        assert session.light() == 96
    assert fake.connections == 2


def test_tv_que_cai_a_cada_pedido_vira_erro_e_nao_repeticao_sem_fim(make_tv):
    fake = make_tv()
    fake.drop_next = 10
    with lgtv.Session(fake.tv) as session, pytest.raises(lgtv.Unreachable):
        session.light()
    assert fake.connections == 1


def test_tv_lenta_tem_limite(make_tv):
    fake = make_tv()
    fake.silent = True
    started = time.monotonic()
    with pytest.raises(lgtv.Unreachable):
        lgtv.Session(fake.tv, connect=lambda tv: lgtv.connection.Connection(tv, answer=0.3)).light()
    assert time.monotonic() - started < 2


# --- a autorização
def lgtv_config(home, **device):
    path = home / ".config" / "lgtvremote" / "devices.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"default": "192.0.2.7", "devices": {"192.0.2.9": {}, "192.0.2.7": {
        "name": "Sala", "client_key": KEY, "mac": "AA:BB:CC:DD:EE:01", "wifi_mac": "aa-bb-cc-dd-ee-02",
        "lg_uses_unsigned_registration": True, **device}}}))
    return path


def test_copia_a_autorizacao_do_lgtv_sem_mudar_a_dele(home):
    path = lgtv_config(home)
    before = path.read_bytes()
    copied = lgtv.import_from_lgtv()
    assert copied == lgtv.known() == lgtv.Tv("192.0.2.7", KEY, ("aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02"), "Sala", signed=False)
    assert path.read_bytes() == before


def test_a_chave_fica_so_para_o_usuario_e_fora_do_log(home, caplog, make_tv):
    caplog.set_level(logging.DEBUG)
    lgtv_config(home)
    tv = lgtv.import_from_lgtv()
    folder = paths.module_dir("lgtv")
    assert [stat.S_IMODE(each.stat().st_mode) for each in (folder, folder / "tv.json")] == [0o700, 0o600]
    assert [each.name for each in folder.iterdir()] == ["tv.json"]
    fake = make_tv(on=False)
    lgtv.prepare(fake.tv, wake=fake.turn_on, **QUICK)
    assert KEY not in caplog.text and KEY not in repr(tv)


@pytest.mark.parametrize("content", (None, "{", "[]", '{"devices": {"192.0.2.7": {"name": "x"}}}'))
def test_sem_autorizacao_para_copiar_nada_e_gravado(home, content):
    if content is not None:
        path = home / ".config" / "lgtvremote" / "devices.json"
        path.parent.mkdir(parents=True)
        path.write_text(content)
    assert lgtv.import_from_lgtv() is None
    assert lgtv.known() is None and not paths.module_dir("lgtv").exists()


# --- Wake-on-LAN
def test_pacote_de_ligar():
    assert wake_module.packet("aa:bb:cc:dd:ee:01") == b"\xff" * 6 + bytes.fromhex("aabbccddee01") * 16
    assert "192.0.2.255" in wake_module.targets("192.0.2.7") and "192.0.2.7" in wake_module.targets("192.0.2.7")


# --- parear pelo código que a TV mostra
def pairing_with(fake):
    return lgtv.Pairing("127.0.0.1", port=fake.port, secure=False, answer=2.0)


@pytest.mark.parametrize("unsigned_only", (False, True))
def test_pareia_pelo_codigo_e_grava_a_tv(make_tv, caplog, unsigned_only):
    caplog.set_level(logging.DEBUG)
    fake = make_tv()
    fake.pairing, fake.unsigned_only = "PIN", unsigned_only
    pairing = pairing_with(fake)
    assert pairing.start() is True and lgtv.known() is None
    paired = pairing.finish(CODE)
    assert (paired.key, paired.name, paired.macs) == (KEY, "OLED55", ("aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02"))
    assert lgtv.known() == lgtv.Tv("127.0.0.1", KEY, paired.macs, "OLED55", signed=not unsigned_only)
    assert fake.prompts == 1 and KEY not in caplog.text and CODE not in caplog.text


def test_parear_de_novo_a_mesma_tv_nao_perde_o_que_liga_ela(make_tv, monkeypatch):
    def refuse(_session):
        raise lgtv.TvError("sem resposta")
    fake = make_tv()
    fake.pairing = "PIN"
    pairing_with(fake).start()
    macs = ("aa:bb:cc:dd:ee:01",)
    monkeypatch.setattr(pairing_module.Session, "macs", refuse)
    for host, expected in (("127.0.0.1", macs), ("192.0.2.9", ())):          # a noutro endereço pode ser outra TV
        lgtv.save(lgtv.Tv(host, "chave antiga", macs, "Sala"))
        pairing = pairing_with(fake)
        pairing.start()
        assert (pairing.finish(CODE).macs, lgtv.known().macs) == (expected, expected)


def test_codigo_errado_nao_grava_nada_e_da_para_comecar_de_novo(make_tv):
    fake = make_tv()
    fake.pairing = "PIN"
    pairing = pairing_with(fake)
    pairing.start()
    with pytest.raises(lgtv.TvError):
        pairing.finish("00000000")
    assert lgtv.known() is None
    pairing.start()
    assert pairing.finish(CODE).key == KEY


def test_tv_sem_codigo_espera_a_pessoa_aceitar_nela(make_tv):
    fake = make_tv()
    pairing = pairing_with(fake)
    assert pairing.start() is False
    assert pairing.finish().key == KEY


# --- achar a TV na rede
def test_acha_quem_fala_como_a_tv_e_ignora_as_outras_portas_abertas(make_tv, monkeypatch):
    fake = make_tv()
    monkeypatch.setattr(discovery, "_network", lambda _address: ("127.0.0.1", "127.0.0.2"))
    assert lgtv.find(port=fake.port, secure=False) == ("127.0.0.1",)
    fake.turn_off()
    assert lgtv.find(port=fake.port, secure=False) == ()


def test_so_procura_em_rede_particular():
    assert len(discovery._network("192.168.0.7")) == 254
    assert discovery._network("8.8.8.8") == discovery._network("") == ()


def test_o_endereco_novo_vem_do_mac(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "_call", lambda _hosts: None)
    table, tv = tmp_path / "arp", lgtv.Tv("192.168.0.7", KEY, ("aa:bb:cc:dd:ee:01",))
    row = "{} 0x1 {} {} * wlan0\n"
    for rows, expected in (
            ([("192.168.0.9", "0x2", "aa:bb:cc:dd:ee:01")], "192.168.0.9"),
            ([("192.168.0.9", "0x0", "aa:bb:cc:dd:ee:01")], ""),
            ([("192.168.0.7", "0x2", "aa:bb:cc:dd:ee:01"), ("192.168.0.9", "0x2", "aa:bb:cc:dd:ee:99")], "")):
        table.write_text("IP address HW type Flags HW address Mask Device\n" + "".join(row.format(*each) for each in rows))
        assert discovery.locate(tv, neighbours=str(table), answer=0) == expected


def test_tv_noutro_endereco_e_achada_no_preparo_e_gravada(make_tv):
    from dataclasses import replace
    fake = make_tv()
    old = replace(fake.tv, host="127.0.0.9")
    lgtv.save(old)
    result = lgtv.prepare(old, wake=lambda _tv: None, look_again=0, locate=lambda tv: "" if tv.host == "127.0.0.1" else "127.0.0.1",
                          **QUICK)
    assert (result.outcome, lgtv.known().host) == (lgtv.DONE, "127.0.0.1")


# --- o que ela mostra agora ---------------------------------------------------------------------------
@pytest.fixture
def watch():
    made = lgtv.Watch(locate=lambda _tv: "", look_again=0.0)
    yield made
    made.close()


def test_a_vigia_diz_o_que_a_tv_mostra_numa_conexao_so(make_tv, watch):
    fake = make_tv()
    assert watch.look(fake.tv, 1) == lgtv.Look(lgtv.OTHER, "com.webos.app.home")
    fake.app = "com.webos.app.hdmi1"
    assert watch.look(fake.tv, 1).state == lgtv.SHOWS
    assert watch.look(fake.tv, 2).state == lgtv.OTHER
    fake.state = "Active Standby"
    assert watch.look(fake.tv, 1).state == lgtv.OFF
    assert fake.connections == 1


def test_a_vigia_atravessa_a_tv_que_desliga_e_volta(make_tv, watch):
    fake = make_tv()
    fake.app = "com.webos.app.hdmi1"
    assert watch.look(fake.tv, 1).state == lgtv.SHOWS
    fake.turn_off()
    assert watch.look(fake.tv, 1).state == lgtv.SILENT
    fake.turn_on()
    assert watch.look(fake.tv, 1).state == lgtv.SHOWS


def test_a_vigia_com_a_chave_recusada_pergunta_uma_vez_so(make_tv, watch):
    fake = make_tv()
    fake.key = "outra"
    assert [watch.look(fake.tv, 1).state for _ in range(3)] == [lgtv.DENIED] * 3
    assert fake.connections == 1


def test_a_vigia_acha_a_tv_que_mudou_de_endereco(make_tv):
    fake = make_tv()
    lost = lgtv.Tv("127.0.0.9", KEY, fake.tv.macs, "TV", port=fake.port, secure=False)
    lgtv.save(lost)
    watch = lgtv.Watch(locate=lambda _tv: "127.0.0.1", look_again=0.0)
    assert watch.look(lost, 1).state == lgtv.SILENT
    assert lgtv.known().host == "127.0.0.1"
    watch.close()
