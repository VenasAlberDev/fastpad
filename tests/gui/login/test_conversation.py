"""A conversa da tela de login com quem autentica, com um LightDM de mentira."""
import dataclasses
import logging

import pytest

import gui_support

gui_support.bootstrap()

from system import last_login  # noqa: E402
from ui.login.conversation import Conversation  # noqa: E402
from ui.login.lightdm_types import Session, User  # noqa: E402
from ui.login.screen import State  # noqa: E402


class FakeService:
    def __init__(self, users, other=False, opens=True):
        self._users, self._other, self.opens = users, other, opens
        self.log, self.power = [], {}

    def users(self): return self._users
    def allows_other(self): return self._other
    def suggested_user(self): return ""
    def sessions(self): return [Session("cinnamon", "Cinnamon"), Session("xfce", "Xfce")]
    def default_session(self): return "cinnamon"
    def authenticate(self, login): self.log.append(("authenticate", login))
    def respond(self, text): self.log.append(("respond", text))
    def cancel(self): self.log.append(("cancel",))
    def power_actions(self): return self.power

    def start(self, session):
        self.log.append(("start", session))
        return self.opens


class FakeScreen:
    def __init__(self):
        self.state = State()

    def update(self, **changes):
        self.state = dataclasses.replace(self.state, **changes)


ANA, BIA = User("ana", "Ana", "", ""), User("bia", "Bia", "", "xfce")


@pytest.fixture
def talk(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    def build(users=(ANA, BIA), leave=None, **options):
        service, screen, closed = FakeService(list(users), **options), FakeScreen(), []
        conversation = Conversation(service, lambda: closed.append(True), leave)
        conversation.start(screen)
        return conversation, service, screen, closed
    return build


def write(conversation, text):
    for character in text:
        conversation.act("type", character)


def answer(conversation, service, accepted):
    """O caminho de quem tem senha: a pergunta, a resposta e o resultado."""
    service.on_prompt("Password: ", True)
    write(conversation, "abc")
    conversation.act("enter", None)
    service.on_complete(accepted)


def test_senha_certa_abre_a_sessao_da_pessoa_e_a_lembra(talk):
    conversation, service, screen, closed = talk()
    service.on_prompt("Password: ", True)
    write(conversation, "abc")
    assert (screen.state.typed, screen.state.revealed) == (3, None)
    conversation.act("enter", None)
    assert service.log[-1] == ("respond", "abc") and screen.state.busy and screen.state.typed == 0
    service.on_complete(True)
    assert service.log[-1] == ("start", "cinnamon") and closed and last_login.read() == "ana"


def test_senha_errada_avisa_e_deixa_tentar_de_novo(talk):
    conversation, service, screen, closed = talk()
    service.on_prompt("Password: ", True)
    write(conversation, "x")
    conversation.act("enter", None)
    service.on_complete(False)
    assert screen.state.failed and screen.state.message and not screen.state.busy and not closed
    assert service.log[-1] == ("authenticate", "ana")
    service.on_prompt("Password: ", True)
    assert screen.state.failed                                  # o aviso fica até a pessoa digitar
    write(conversation, "y")
    assert not screen.state.failed and conversation.typed == "y"


def test_mostrar_antes_de_digitar_ja_vale_para_o_que_vier(talk):
    conversation, service, screen, _closed = talk()
    service.on_prompt("Password: ", True)
    conversation.act("reveal", None)
    assert screen.state.revealed == ""
    write(conversation, "a")
    assert screen.state.revealed == "a"
    conversation.act("reveal", None)
    assert screen.state.revealed is None


def test_o_motivo_que_o_sistema_deu_aparece_no_lugar_do_aviso_comum(talk):
    _conversation, service, screen, _closed = talk()
    service.on_message("Conta bloqueada", True)
    service.on_complete(False)
    assert (screen.state.message, screen.state.failed) == ("Conta bloqueada", True)


def test_enter_antes_da_pergunta_responde_quando_ela_chega(talk):
    conversation, service, _screen, _closed = talk()
    write(conversation, "abc")
    conversation.act("enter", None)
    assert ("respond", "abc") not in service.log
    service.on_prompt("Password: ", True)
    assert service.log[-1] == ("respond", "abc")


def test_trocar_de_pessoa_apaga_a_senha_e_usa_a_sessao_dela(talk):
    conversation, service, screen, _closed = talk()
    write(conversation, "abc")
    conversation.act("person", 1)
    assert conversation.typed == "" and screen.state.typed == 0 and screen.state.session == "Xfce"
    assert service.log[-2:] == [("cancel",), ("authenticate", "bia")]


def test_quem_entrou_por_ultimo_ja_vem_escolhido(talk):
    last_login.write("bia")
    _conversation, service, screen, _closed = talk()
    assert screen.state.person == 1 and service.log == [("authenticate", "bia")]


def test_no_lugar_da_original_continua_com_a_pessoa_dela_e_lhe_conta_quem_entrou(talk, tmp_path):
    state = tmp_path / "slick-greeter/state"
    state.parent.mkdir()
    state.write_text("[greeter]\nlast-user=bia\nOutra=1\n")
    last_login.write("ana")
    left = []
    conversation, service, screen, _closed = talk(leave=lambda: left.append(True))
    assert screen.state.person == 1 and screen.state.original
    conversation.act("person", 0)
    answer(conversation, service, True)
    assert state.read_text().split() == ["[greeter]", "last-user=ana", "Outra=1"]
    assert not left


@pytest.mark.parametrize("content", [None, "sem seção", "[greeter]\n"])
def test_estado_da_original_que_falta_ou_nao_se_entende_nao_atrapalha(talk, tmp_path, content):
    state = tmp_path / "slick-greeter/state"
    if content is not None:
        state.parent.mkdir()
        state.write_text(content)
    last_login.write("bia")
    conversation, service, screen, closed = talk(leave=lambda: None)
    assert screen.state.person == 1
    answer(conversation, service, True)
    assert closed and (content != "sem seção" or state.read_text() == content)


def test_so_no_lugar_da_original_ha_o_botao_dela(talk):
    assert not talk()[2].state.original
    left = []
    conversation, _service, screen, _closed = talk(leave=lambda: left.append(True))
    write(conversation, "abc")
    conversation.act("original", None)
    assert left and conversation.typed == ""


def test_quem_nao_esta_na_lista_escreve_o_nome_e_ele_aparece(talk):
    conversation, service, screen, _closed = talk(users=(), other=True)
    assert service.log == [("authenticate", "")]
    service.on_prompt("login:", False)
    write(conversation, "caio")
    assert screen.state.revealed == "caio" and screen.state.message == ""
    conversation.act("enter", None)
    service.on_prompt("Password: ", True)
    write(conversation, "s")
    assert screen.state.revealed is None


def test_sessao_escolhida_na_lista_e_a_que_abre(talk):
    conversation, service, screen, _closed = talk()
    conversation.act("session", None)
    assert screen.state.choices == ("Cinnamon", "Xfce")
    conversation.act("choice", 1)
    assert screen.state.choices == () and screen.state.session == "Xfce"
    answer(conversation, service, True)
    assert service.log[-1] == ("start", "xfce")


def test_sessao_que_nao_abre_devolve_a_tela(talk):
    conversation, service, screen, closed = talk(opens=False)
    answer(conversation, service, True)
    assert screen.state.failed and not screen.state.busy and not closed


def test_desligar_recusado_pelo_sistema_vira_aviso(talk):
    conversation, service, screen, _closed = talk()

    def refuse():
        raise RuntimeError("não")
    service.power = {"shutdown": refuse}
    conversation.act("power", None)
    conversation.act("choice", 0)
    assert screen.state.failed and screen.state.choices == ()


def test_a_senha_nao_vai_para_o_log(talk, caplog):
    caplog.set_level(logging.DEBUG)
    conversation, service, _screen, _closed = talk(opens=False)
    service.on_prompt("Password: ", True)
    write(conversation, "segredo")
    conversation.act("reveal", None)
    conversation.act("enter", None)
    service.on_complete(False)
    service.on_prompt("Password: ", True)
    write(conversation, "segredo")
    conversation.act("enter", None)
    service.on_complete(True)
    assert "segredo" not in caplog.text


def test_a_foto_publicada_pela_pessoa_vale_no_lugar_da_do_sistema(talk, monkeypatch):
    from system import login_files
    monkeypatch.setattr(login_files, "published", lambda login, name: b"rosto" if (login, name) == ("ana", "face") else None)
    screen = talk(users=(ANA, BIA._replace(picture="/icones/bia")))[2]
    assert [person.picture for person in screen.state.people] == [b"rosto", "/icones/bia"]


def test_conta_recusada_sem_pergunta_nao_tenta_de_novo_sozinha(talk):
    conversation, service, screen, closed = talk()
    service.on_complete(False)
    assert service.log == [("authenticate", "ana")], "senão, o sistema recusa e a tela pede de novo, sem fim"
    assert screen.state.failed and screen.state.message and not screen.state.busy
    conversation.act("enter", None)
    assert service.log == [("authenticate", "ana")] * 2
    service.on_complete(False)
    assert len(service.log) == 2 and not screen.state.busy and not closed


def test_depois_da_recusa_sem_pergunta_a_senha_digitada_vale(talk):
    conversation, service, _screen, closed = talk()
    service.on_complete(False)
    write(conversation, "abc")
    conversation.act("enter", None)
    service.on_prompt("Password: ", True)
    assert service.log[-1] == ("respond", "abc")
    service.on_complete(True)
    assert closed


def test_senha_errada_e_depois_recusa_sem_pergunta_param_no_aviso(talk):
    conversation, service, screen, _closed = talk()
    answer(conversation, service, False)
    service.on_message("Conta bloqueada", True)
    service.on_complete(False)
    assert service.log.count(("authenticate", "ana")) == 2 and screen.state.message == "Conta bloqueada"


def test_conta_sem_senha_so_entra_quando_a_pessoa_confirma(talk):
    conversation, service, screen, closed = talk()
    service.on_complete(True)
    assert not closed and not screen.state.busy and screen.state.message and not screen.state.failed
    conversation.act("person", 1)
    service.on_complete(True)
    assert service.log[-1] == ("authenticate", "bia") and not closed
    conversation.act("enter", None)
    assert service.log[-1] == ("start", "xfce") and closed and last_login.read() == "bia"


def test_conta_sem_senha_que_confirmou_antes_do_resultado_entra(talk):
    conversation, service, _screen, closed = talk()
    conversation.act("enter", None)
    service.on_complete(True)
    assert closed


def test_conta_sem_senha_cuja_sessao_nao_abre_mostra_o_aviso_e_deixa_tentar(talk):
    conversation, service, screen, closed = talk(opens=False)
    service.on_complete(True)
    conversation.act("enter", None)
    warning = screen.state.message
    service.on_complete(True)
    assert screen.state.failed and screen.state.message == warning and not closed
    service.opens = True
    conversation.act("enter", None)
    assert closed


def test_errar_a_senha_mantem_a_sessao_escolhida(talk):
    conversation, service, screen, _closed = talk()
    conversation.act("session", None)
    conversation.act("choice", 1)
    answer(conversation, service, False)
    assert screen.state.session == "Xfce"
    answer(conversation, service, True)
    assert service.log[-1] == ("start", "xfce")
