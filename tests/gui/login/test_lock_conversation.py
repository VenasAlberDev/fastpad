"""A conversa da tela de bloqueio com o bloqueio original, com um original de mentira."""
import dataclasses
import logging

import pytest

import gui_support

gui_support.bootstrap()

from ui.login.lock_conversation import LockConversation  # noqa: E402
from ui.login.original_lock import NotThere, Reading  # noqa: E402
from ui.login.screen import State  # noqa: E402


class FakeOriginal:
    """O que o de verdade faz: guarda o texto, confere depois de `finish` e se esvazia ao conferir e ao dormir."""

    def __init__(self, switch=True):
        self.can_switch, self.text, self.awake, self.busy = switch, "", True, False
        self.caps = self.error = self.info = ""
        self.sent, self.switched, self.gone = [], 0, False

    def read(self):
        if self.gone:
            raise NotThere("saiu")
        if not self.awake and not self.busy:
            return Reading(False, False, len(self.text), error=self.error)
        return Reading(self.awake, self.busy, len(self.text), self.caps, self.error, self.info)

    def insert(self, text): self.text += text
    def erase(self): self.text = self.text[:-1]
    def switch_user(self): self.switched += 1

    def confirm(self):
        self.sent.append(self.text)
        self.text, self.busy, self.error = "", True, ""

    def finish(self, error):
        self.busy, self.error = False, error


class FakeScreen:
    def __init__(self):
        self.state = State(family="xbox")

    def update(self, **changes):
        self.state = dataclasses.replace(self.state, **changes)


@pytest.fixture
def talk():
    def build(**options):
        original, screen = FakeOriginal(**options), FakeScreen()
        conversation = LockConversation(original)
        conversation.start(screen)
        return conversation, original, screen
    return build


def write(conversation, text):
    for character in text:
        conversation.act("type", character)


def test_a_senha_vai_direto_para_o_campo_do_original(talk):
    conversation, original, screen = talk()
    write(conversation, "abç")
    conversation.act("erase", None)
    assert original.text == "ab" and (screen.state.typed, screen.state.revealed) == (2, None)
    conversation.act("enter", None)
    assert original.sent == ["ab"] and screen.state.busy and screen.state.typed == 0


def test_senha_errada_avisa_ate_a_pessoa_digitar_e_o_mesmo_erro_de_novo_avisa_de_novo(talk):
    conversation, original, screen = talk()
    for _attempt in range(2):
        write(conversation, "x")
        assert not screen.state.failed
        conversation.act("enter", None)
        conversation.refresh()
        original.finish("Senha incorreta")
        conversation.refresh()
        assert (screen.state.failed, screen.state.message, screen.state.busy) == (True, "Senha incorreta", False)


def test_conferindo_nada_e_escrito(talk):
    conversation, original, _screen = talk()
    conversation.act("enter", None)
    write(conversation, "abc")
    conversation.act("enter", None)
    assert original.text == "" and original.sent == [""]


def test_o_teclado_fisico_aparece_na_contagem_e_esconde_o_da_tela(talk):
    conversation, original, screen = talk()
    write(conversation, "a")
    original.text += "b"
    conversation.refresh()
    assert (screen.state.typed, screen.state.family) == (2, "")


def test_mostrar_so_revela_o_que_foi_escrito_por_esta_tela(talk):
    conversation, original, screen = talk()
    write(conversation, "a")
    original.text += "b"
    write(conversation, "c")
    conversation.act("reveal", None)
    assert screen.state.revealed == "a●c"
    original.text = "a"                                 # apagou no teclado físico
    conversation.refresh()
    assert screen.state.revealed == "a"
    conversation.act("reveal", None)
    assert screen.state.revealed is None


def test_dormindo_confirmar_espera_o_original_pedir_a_senha(talk):
    conversation, original, screen = talk()
    original.awake = False
    write(conversation, "abc")
    conversation.act("enter", None)
    assert original.sent == [] and screen.state.busy
    original.awake = True
    conversation.refresh()
    assert original.sent == ["abc"]


def test_dormindo_e_vazio_confirmar_so_acorda(talk):
    conversation, original, screen = talk()
    original.awake = False
    conversation.act("enter", None)
    original.awake = True
    conversation.refresh()
    assert original.sent == [] and not screen.state.busy


def test_ao_dormir_o_original_se_esvazia_e_a_senha_deixa_de_ser_mostrada(talk):
    conversation, original, screen = talk()
    write(conversation, "abc")
    conversation.act("reveal", None)
    original.awake, original.text = False, ""
    conversation.refresh()
    assert (screen.state.typed, screen.state.revealed) == (0, None) and conversation.known == []


def test_caps_lock_e_avisos_do_original_aparecem_sem_cor_de_erro(talk):
    conversation, original, screen = talk()
    original.caps = "Caps Lock ligado"
    conversation.refresh()
    assert (screen.state.message, screen.state.failed) == ("Caps Lock ligado", False)
    original.info = "A senha vence amanhã"
    conversation.refresh()
    assert screen.state.message == "A senha vence amanhã"


def test_trocar_de_usuario_so_quando_o_original_permite(talk):
    conversation, original, screen = talk()
    assert screen.state.session and not screen.state.power
    conversation.act("session", None)
    assert original.switched == 1
    assert talk(switch=False)[2].state.session == ""


def test_original_que_sai_no_meio_avisa_quem_chama(talk):
    conversation, original, _screen = talk()
    original.gone = True
    with pytest.raises(NotThere):
        conversation.act("type", "a")


def test_a_senha_nao_vai_para_o_log(talk, caplog):
    caplog.set_level(logging.DEBUG)
    conversation, _original, _screen = talk()
    write(conversation, "segredo")
    conversation.act("reveal", None)
    conversation.act("enter", None)
    assert "segredo" not in caplog.text


def refuse(original, conversation, seen_checking):
    """O original confere e recusa. Sem `seen_checking`, tudo entre duas leituras."""
    original.confirm()
    if seen_checking:
        conversation.refresh()
    original.finish("Senha incorreta")
    conversation.refresh()


@pytest.mark.parametrize("seen_checking", [True, False])
def test_senha_errada_no_teclado_fisico_avisa_sempre_mesmo_se_a_conferencia_nao_foi_vista(talk, seen_checking):
    conversation, original, screen = talk()
    for _attempt in range(3):
        original.text = "errada"
        conversation.refresh()
        refuse(original, conversation, seen_checking)
        assert (screen.state.failed, screen.state.message, screen.state.busy) == (True, "Senha incorreta", False)


def test_o_erro_fica_a_vista_mesmo_se_o_original_dormir_ou_ja_digitarem(talk, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("ui.login.lock_conversation.time.monotonic", lambda: clock[0])
    conversation, original, screen = talk()
    original.text = "errada"
    conversation.refresh()
    refuse(original, conversation, True)
    original.awake = False
    conversation.refresh()
    assert screen.state.failed
    original.awake, original.text = True, "a"
    clock[0] += 0.5
    conversation.refresh()
    assert screen.state.failed
    clock[0] += 0.6
    conversation.refresh()
    assert not screen.state.failed and screen.state.message == ""
