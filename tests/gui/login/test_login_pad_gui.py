"""O controle na tela de login: cada botão faz o que a legenda diz, e segurar repete andar e apagar."""
from __future__ import annotations

import time

import pytest

import gui_support

gui_support.bootstrap()

from devices.gamepad_reader import EV_ABS, EV_KEY, PadInput  # noqa: E402
from system.sounds import PLAYER  # noqa: E402
from ui.gtk import Gtk  # noqa: E402
from ui.login import pad as pad_module  # noqa: E402
from ui.login.screen import LoginScreen, Person  # noqa: E402

SOUTH, EAST, NORTH, LB, RB, START = 304, 305, 308, 310, 311, 315


class FakeReader:
    name = "Controle"
    axes = {}

    def axis_values(self):
        return self.axes

    def set_grabbed(self, enabled):
        self.grabbed = enabled


@pytest.fixture
def pad(monkeypatch):
    monkeypatch.setattr(pad_module, "REPEAT_AFTER", 30)
    monkeypatch.setattr(pad_module, "REPEAT_EVERY", 10)
    actions, window = [], Gtk.OffscreenWindow()
    screen = LoginScreen(1920, 1080, lambda *action: actions.append(action))
    window.add(screen)
    screen.update(people=(Person("Ana"),), session="Cinnamon", family="xbox")
    window.show_all()
    wait(0)
    pad = pad_module.ScreenPad(screen)
    pad.group._readers["/dev/input/event99"] = FakeReader()        # nenhum controle de verdade
    pad.actions = actions
    yield pad
    pad.release()
    window.destroy()


def wait(seconds):
    end = time.monotonic() + seconds
    while Gtk.events_pending() or time.monotonic() < end:
        Gtk.main_iteration_do(False)


def send(pad, kind, code, value, **extra):
    pad.receive(PadInput(kind, code, value, time.monotonic(), path="/dev/input/event99", **extra))


def tap(pad, code):
    send(pad, EV_KEY, code, 1)
    send(pad, EV_KEY, code, 0)


def test_cada_botao_faz_o_que_a_legenda_diz(pad):
    for code in (SOUTH, EAST, NORTH, START):
        tap(pad, code)
    assert pad.actions == [("type", "q"), ("erase", None), ("reveal", None), ("enter", None)]
    tap(pad, RB)
    tap(pad, SOUTH)
    assert pad.actions[-1] == ("type", "1")


def sounds_of(monkeypatch):
    """`heard(ação)`: os sons que ela pediu."""
    played = []
    monkeypatch.setattr(PLAYER, "play", lambda event: event and played.append(event))

    def heard(act):
        played.clear()
        act()
        return list(played)
    return heard


def test_cada_botao_tem_o_som_da_sua_funcao(pad, monkeypatch):
    heard = sounds_of(monkeypatch)
    assert [heard(lambda: tap(pad, code)) for code in (SOUTH, START, EAST, RB)] == [["click"], ["click"], ["erase"], ["page"]]


def test_a_tecla_da_tela_soa_como_o_botao_que_a_substitui(pad, monkeypatch):
    heard = sounds_of(monkeypatch)
    found = {key.name: pad.screen.keyboard.items()[row, column]
             for row, keys in enumerate(pad.screen.keys.rows()) for column, key in enumerate(keys)}
    for name, sound in (("q", "click"), ("space", "click"), ("enter", "click"), ("erase", "erase"),
                        ("symbols", "page"), ("accents", "page"), ("shift", "shift_on")):
        assert heard(found[name].clicked) == [sound], name


def test_o_som_do_shift_diz_como_ele_ficou(pad, monkeypatch):
    heard = sounds_of(monkeypatch)
    assert [heard(lambda: tap(pad, LB)) for _time in range(3)] == [["shift_on"], ["shift_lock"], ["shift_off"]]


def test_mostrar_e_esconder_a_senha_soam_diferente_pelo_botao_e_pelo_olho(pad, monkeypatch):
    heard = sounds_of(monkeypatch)
    for act in (lambda: tap(pad, NORTH), pad.screen.eye.clicked):
        pad.screen.update(revealed=None)
        assert heard(act) == ["reveal_on"]
        pad.screen.update(revealed="abc")
        assert heard(act) == ["reveal_off"]


def test_apagar_segurado_soa_a_cada_letra(pad, monkeypatch):
    heard = sounds_of(monkeypatch)

    def hold():
        send(pad, EV_KEY, EAST, 1)
        wait(0.1)
        send(pad, EV_KEY, EAST, 0)
    asked = heard(hold)
    assert len(asked) > 1 and set(asked) == {"erase"}
    assert len(asked) == pad.actions.count(("erase", None))


def test_andar_soa_como_nas_categorias_do_menu_rapido_e_so_quando_a_selecao_muda(pad, monkeypatch):
    heard = []
    monkeypatch.setattr(PLAYER, "play", heard.append)
    pad.screen.move("right")
    pad.screen.move("down")
    assert heard == ["item_side", "item_side"]
    pad.screen.selected = "power"
    heard.clear()
    assert not pad.screen.move("right") and heard == []


def test_numa_lista_os_botoes_do_teclado_nao_soam(pad, monkeypatch):
    heard = []
    monkeypatch.setattr(PLAYER, "play", heard.append)
    pad.screen.update(choices=("Suspender", "Desligar"), choices_title="Desligar")
    for code in (LB, RB, NORTH, EAST):
        tap(pad, code)
    assert not [event for event in heard if event]


def test_o_lb_e_a_tecla_shift_uma_letra_depois_travado_depois_solto(pad):
    tap(pad, LB)
    tap(pad, SOUTH)
    tap(pad, SOUTH)
    tap(pad, LB)
    tap(pad, LB)
    tap(pad, SOUTH)
    tap(pad, SOUTH)
    tap(pad, LB)
    tap(pad, SOUTH)
    assert [text for _action, text in pad.actions] == ["Q", "q", "Q", "Q", "q"]
    assert pad.screen.selected == (0, 0)


@pytest.mark.parametrize("push, back", [
    ((EV_ABS, 16, 1, {}), (EV_ABS, 16, 0, {})),
    ((EV_ABS, 0, 200, {"transition": 1, "normalized": 1.0}), (EV_ABS, 0, 0, {"transition": 0})),
    ((EV_KEY, 547, 1, {}), (EV_KEY, 547, 0, {})),
], ids=["direcional", "analogico", "direcional-botao"])
def test_andar_um_passo_e_repetir_so_enquanto_seguro(pad, push, back):
    send(pad, *push[:3], **push[3])
    assert pad.screen.selected == (0, 1)
    wait(0.2)
    assert pad.screen.selected[1] > 3
    send(pad, *back[:3], **back[3])
    stopped = pad.screen.selected
    wait(0.1)
    assert pad.screen.selected == stopped


def test_segurar_apaga_varias_e_soltar_para(pad):
    send(pad, EV_KEY, EAST, 1)
    wait(0.15)
    send(pad, EV_KEY, EAST, 0)
    erased = len(pad.actions)
    assert erased > 3 and set(pad.actions) == {("erase", None)}
    wait(0.1)
    assert len(pad.actions) == erased


def test_perder_o_foco_para_a_repeticao(pad):
    send(pad, EV_KEY, EAST, 1)
    pad.set_grabbed(False)
    before = len(pad.actions)
    wait(0.1)
    assert len(pad.actions) == before


def test_numa_lista_o_botao_de_apagar_fecha_e_os_outros_nao_mexem_na_senha(pad):
    pad.screen.update(choices=("Suspender", "Desligar"), choices_title="Desligar")
    for code in (NORTH, START, RB, EAST):
        tap(pad, code)
    assert pad.actions == [("close", None)]


@pytest.mark.parametrize("driver, family", [("playstation", "playstation"), ("sony", "playstation"), ("xpad", "xbox"), ("", "xbox")])
def test_a_legenda_segue_o_controle_em_uso(pad, monkeypatch, driver, family):
    monkeypatch.setattr(pad_module.identity, "input_driver", lambda _path: driver)
    pad.screen.update(family="")
    tap(pad, NORTH)
    assert pad.screen.state.family == family


def test_cada_uso_e_avisado_antes_da_acao(pad):
    """O bloqueio original não vê o controle: é este aviso que o mantém acordado."""
    order = []
    pad.on_used = lambda: order.append("uso")
    pad.screen.on_action = lambda *_action: order.append("ação")
    tap(pad, NORTH)
    assert order == ["uso", "ação"]


def test_a_diagonal_do_analogico_anda_so_para_onde_ele_mais_empurra(pad):
    """Descer com o analógico um pouco inclinado escolhia a tecla de baixo e, em seguida, a do lado."""
    reader = pad.group._readers["/dev/input/event99"]
    reader.axes = {0: 0.5, 1: 0.95}
    pad.group.active = "/dev/input/event99"
    send(pad, EV_ABS, 1, 31000, transition=1, normalized=0.95)
    below = pad.screen.selected
    assert below[0] == 1
    send(pad, EV_ABS, 0, 16000, transition=1, normalized=0.5)
    assert pad.screen.selected == below


def test_apertar_um_botao_encerra_a_repeticao_da_direcao(pad):
    """Com o dedo ainda no direcional, a seleção andava logo depois de a tecla ser digitada."""
    send(pad, EV_ABS, 16, 1)
    chosen = pad.screen.selected
    tap(pad, SOUTH)
    wait(0.1)
    assert pad.screen.selected == chosen and pad.actions == [("type", "w")]


def test_soltar_com_a_tela_ocupada_nao_anda_mais_um_passo(pad):
    """O aviso de que soltaram e o temporizador da repetição ficam prontos juntos: o aviso vem primeiro."""
    send(pad, EV_ABS, 16, 1)
    chosen = pad.screen.selected
    pad.group._call_soon(pad.receive, PadInput(EV_ABS, 16, 0, time.monotonic(), path="/dev/input/event99"))
    time.sleep(0.06)
    wait(0.05)
    assert pad.screen.selected == chosen
