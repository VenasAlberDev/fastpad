"""Modo mouse: regras puras de movimento, rolagem, gatilhos e botões (`input/mouse.py`)."""
import math

import pytest

from input.buttons import BUTTON_NAMES
from input.mouse import (
    BACK, DEFAULT_ACTIONS, FORWARD, LEFT_CLICK, LT, POINTER_SPEED, RB, RIGHT_CLICK, RT, SELECT, START, WHEEL_DOWN, WHEEL_RIGHT, WHEEL_SPEED,
    WHEEL_UP, Action, MouseEngine, MouseSettings, WheelClicks, WheelUnits, actions_from_json, actions_to_json,
    normalize_combo, pad_layout, settings_for,
)

X, Y, Z, RX, RY, RZ, GAS, BRAKE, HAT_X = 0, 1, 2, 3, 4, 5, 9, 10, 16
STICK, TRIGGER = (0, 255), (0, 255)
DS4 = {X: STICK, Y: STICK, Z: TRIGGER, RX: STICK, RY: STICK, RZ: TRIGGER, HAT_X: (-1, 1)}
ANDROID = {X: STICK, Y: STICK, Z: STICK, RZ: STICK, GAS: TRIGGER, BRAKE: TRIGGER}
HOME, A, L3, R3, KEY_Y = 316, 304, 317, 318, 308


def engine(ranges=DS4, **kwargs):
    made = MouseEngine(ranges, **kwargs)
    for axis in made.layout.triggers:
        made.axis(axis, 0)
    for axis in (*made.layout.pointer, *made.layout.wheel):
        made.axis(axis, 127.5)
    return made


def clicks(made, wheel, steps=1, seconds=0.008):
    return [each for _ in range(steps) for each in wheel.add(*made.step(seconds)[2])]


def travel(made, step, seconds=1.0):
    x = y = 0
    for _ in range(round(seconds / step)):
        dx, dy, _wheel = made.step(step)
        x, y = x + dx, y + dy
    return x, y


# --- eixos
def test_eixos_por_tipo_de_controle():
    assert pad_layout(DS4) == ((X, Y), (RX, RY), {Z: LT, RZ: RT})
    assert pad_layout(ANDROID) == ((X, Y), (Z, RZ), {BRAKE: LT, GAS: RT})
    assert pad_layout((X, Y, Z, RZ)) == ((X, Y), (Z, RZ), {}), "gatilhos só como botões"
    assert pad_layout(()) == ((), (), {})


# --- ponteiro
@pytest.mark.parametrize("step", (0.001, 0.004, 0.008, 0.02))
def test_velocidade_nao_depende_do_intervalo_entre_passos(step):
    made = engine()
    made.axis(X, 255)
    assert travel(made, step)[0] == pytest.approx(POINTER_SPEED, rel=0.01)


@pytest.mark.parametrize("angle", range(0, 360, 15))
def test_mesma_velocidade_em_qualquer_direcao(angle):
    made = engine()
    made.axis(X, 127.5 + 127.5 * math.cos(math.radians(angle)))
    made.axis(Y, 127.5 + 127.5 * math.sin(math.radians(angle)))
    assert math.hypot(*travel(made, 0.008)) == pytest.approx(POINTER_SPEED, rel=0.01)


def test_canto_do_analogico_quadrado_nao_passa_da_velocidade_maxima():
    made = engine()
    made.axis(X, 255)
    made.axis(Y, 255)
    assert math.hypot(*travel(made, 0.008)) == pytest.approx(POINTER_SPEED, rel=0.01)


def test_movimento_lento_anda_e_o_centro_fica_parado():
    made = engine()
    made.axis(X, 128)
    assert travel(made, 0.008) == (0, 0)
    made.axis(X, 127.5 + 127.5 * 0.22)
    assert 5 < travel(made, 0.008)[0] < 40, "preciso devagar: menos de um pixel por passo, sem perder a fração"


def test_atraso_do_sistema_nao_vira_salto():
    made = engine()
    made.axis(X, 255)
    assert made.step(3.0)[0] <= POINTER_SPEED * 0.05


# --- rolagem
def test_rolagem_continua_e_o_primeiro_passo_sai_na_hora():
    made = engine()
    made.axis(RY, 0)
    wheel = WheelClicks()
    assert clicks(made, wheel) == [WHEEL_UP]
    steps = clicks(made, wheel, 125)
    assert set(steps) == {WHEEL_UP} and len(steps) == pytest.approx(WHEEL_SPEED, abs=2)
    made.axis(RY, 127)
    assert clicks(made, wheel) == []
    made.axis(RY, 255)
    assert clicks(made, wheel) == [WHEEL_DOWN]


@pytest.mark.parametrize("position, step", ((0, 0.002), (95, 0.002), (95, 0.008)))
def test_rolagem_suave_nao_perde_a_fracao(position, step):
    made, units = engine(), WheelUnits()
    made.axis(RY, position)
    exact = sum(made.step(step)[2][1] for _ in range(500)) * WheelUnits.PER_STEP
    moved = [units.add(*made.step(step)[2]) for _ in range(500)]
    assert {x for x, _y in moved} == {0}
    assert exact < 0 and sum(y for _x, y in moved) == pytest.approx(exact, abs=1.01)
    assert max(-y for _x, y in moved) < WheelUnits.PER_STEP / 3, "aos poucos, nunca um passo inteiro de uma vez"


def test_velocidades_escolhidas():
    normal, fast = engine(), engine(settings=MouseSettings(pointer_speed=200, scroll_speed=50))
    for made in (normal, fast):
        made.axis(X, 255)
        made.axis(RY, 255)
    assert travel(fast, 0.002)[0] == pytest.approx(2 * travel(normal, 0.002)[0], rel=0.01)
    assert fast.step(0.01)[2][1] == pytest.approx(normal.step(0.01)[2][1] / 2)


# --- o que o usuário configura
def test_mapa_gravado_volta_igual():
    actions = {A: Action("command", "~/x.sh --a"), R3: Action("keys", (29, 46)), L3: Action("system", "maximize"),
               RT: Action("button", 2)}
    assert actions_from_json(actions_to_json(actions)) == actions
    assert actions_from_json(None) == DEFAULT_ACTIONS and actions_from_json({}) == {}


def test_cada_controle_tem_o_seu_mapa_e_o_geral_vale_para_os_outros():
    config = {"mouse_actions": actions_to_json({A: Action("button", 1)}), "mouse_profiles": {"pad": {}}}
    assert settings_for(config, "outro").actions == {A: Action("button", 1)}
    assert settings_for(config, "pad").actions == {}


def test_combinacao_precisa_do_home():
    assert normalize_combo([310, 311]) == [] and normalize_combo([HOME]) == []
    assert normalize_combo([HOME, 311]) == [HOME, 311] and normalize_combo([172, KEY_Y]) == [172, KEY_Y]


def test_so_o_eixo_mais_inclinado_rola():
    made = engine()
    made.axis(RX, 255)
    made.axis(RY, 160)
    assert set(clicks(made, WheelClicks(), 60)) == {WHEEL_RIGHT}


def test_analogico_direito_em_z_rz_rola_e_nao_vira_gatilho():
    made = engine(ANDROID)
    assert made.axis(Z, 0) == [] and made.axis(RZ, 255) == []
    assert any(made.step(0.008)[2])
    assert made.axis(GAS, 255) == [(Action("button", LEFT_CLICK), True)]


# --- gatilhos
def test_gatilho_com_botao_e_eixo_clica_uma_vez_so():
    made = engine()
    out = made.key(RT, True) + made.axis(RZ, 60) + made.axis(RZ, 140) + made.axis(RZ, 255)
    assert out == [(Action("button", LEFT_CLICK), True)]
    assert made.axis(RZ, 0) + made.key(RT, False) == [(Action("button", LEFT_CLICK), False)]


def test_gatilho_nao_treme_no_meio_do_curso():
    made = engine()
    out = [each for value in (110, 116, 112, 117, 110, 118, 100) for each in made.axis(RZ, value)]
    assert out == [(Action("button", LEFT_CLICK), True)]


def test_gatilho_apertado_ao_comecar_so_vale_depois_de_solto():
    made = MouseEngine(DS4)
    assert made.axis(RZ, 255) == [] and not made.at_rest
    assert made.axis(RZ, 0) == [], "soltar não clica"
    assert made.axis(RZ, 255) == [(Action("button", LEFT_CLICK), True)]


def test_gatilho_sem_eixo_vale_como_botao():
    made = engine({X: STICK, Y: STICK})
    assert made.key(LT, True) == [(Action("button", RIGHT_CLICK), True)]


# --- botões
def test_mapa_inicial_pedido():
    assert {BUTTON_NAMES[code]: action for code, action in DEFAULT_ACTIONS.items()} == {
        "RT": ("button", LEFT_CLICK), "LT": ("button", RIGHT_CLICK), "←": ("button", BACK), "→": ("button", FORWARD),
        "R3": ("keys", (56, 62)), "L3": ("system", "minimize"),
        "RB": ("system", "next_window"), "LB": ("system", "previous_window"),
        "SELECT": ("keys", (29, 46)), "START": ("keys", (29, 47))}


def test_segurar_repeticao_e_soltar():
    made = engine()
    assert made.key(R3, True) and made.key(R3, True) == [], "a repetição não aperta de novo"
    assert made.key(R3, False) == [(DEFAULT_ACTIONS[R3], False)]
    assert made.key(A, True) == [], "botão livre não faz nada"


def test_direcional_por_eixo_troca_de_lado_sem_deixar_botao_preso():
    made = engine()
    assert made.axis(HAT_X, -1) == [(Action("button", BACK), True)]
    assert made.axis(HAT_X, 1) == [(Action("button", BACK), False), (Action("button", FORWARD), True)]
    assert made.axis(HAT_X, 0) == [(Action("button", FORWARD), False)]


def test_home_segurado_suspende_as_acoes():
    actions = {**DEFAULT_ACTIONS, KEY_Y: Action("button", 2)}
    made = engine(settings=MouseSettings(actions), home_codes=(HOME, 172))
    for home in (HOME, 172):
        made.key(home, True)
        assert made.key(KEY_Y, True) == [] and made.axis(RZ, 255) == []
        made.key(home, False)
        assert made.key(KEY_Y, False) == [] and made.axis(RZ, 0) == [], "o que não apertou não solta"
    assert made.key(KEY_Y, True) == [(actions[KEY_Y], True)]


def test_home_nao_corta_um_arrasto_em_andamento():
    made = engine()
    made.axis(RZ, 255)
    assert made.key(HOME, True) == []
    assert made.axis(RZ, 0) == [(Action("button", LEFT_CLICK), False)]


def test_dois_botoes_com_a_mesma_acao_soltam_so_no_ultimo():
    click = Action("button", LEFT_CLICK)
    made = engine(settings=MouseSettings({A: click, L3: click}))
    assert made.key(A, True) == [(click, True)] and made.key(L3, True) == []
    assert made.key(A, False) == [] and made.key(L3, False) == [(click, False)]


def test_soltar_tudo_ao_sair():
    made = engine()
    made.axis(RZ, 255)
    made.axis(HAT_X, -1)
    assert {action.value for action, pressed in made.release_all() if not pressed} == {LEFT_CLICK, BACK}
    assert made.release_all() == []


def test_botao_ja_apertado_quando_o_modo_comeca_nao_age():
    made = engine()
    made.ignore_until_released([L3])
    assert made.key(L3, True) == [] and made.key(L3, False) == []
    assert made.key(L3, True) == [(DEFAULT_ACTIONS[L3], True)]


# --- botões que podem ser o começo de um atalho
def awaiting(*shortcuts):
    return engine(settings=MouseSettings(shortcuts=tuple(frozenset(each) for each in shortcuts)))


def test_atalho_sem_home_nao_dispara_as_funcoes_dos_seus_botoes():
    made = awaiting((L3, R3))
    assert made.key(L3, True) == [] and made.tick(10.0) == []
    assert made.key(R3, True) == []
    assert made.tick(20.0) == [] and made.key(L3, False) == made.key(R3, False) == []


def test_botao_de_atalho_sozinho_age_ao_soltar_ou_depois_da_espera():
    made = awaiting((L3, R3))
    made.key(L3, True)
    assert made.key(L3, False) == [(DEFAULT_ACTIONS[L3], True), (DEFAULT_ACTIONS[L3], False)]
    made.key(R3, True)
    assert made.tick(1.0) == made.tick(1.3) == []
    assert made.tick(1.41) == [(DEFAULT_ACTIONS[R3], True)] and made.tick(2.0) == []
    assert made.key(R3, False) == [(DEFAULT_ACTIONS[R3], False)]


def test_home_depois_de_select_e_start_nao_copia_nem_cola():
    made = awaiting((SELECT, START))
    for code in (SELECT, HOME, START):
        assert made.key(code, True) == []
    assert made.tick(1.0) == made.tick(9.0) == []


def test_outro_botao_nao_passa_na_frente_do_que_espera():
    made = awaiting((SELECT, START))
    made.key(SELECT, True)
    assert made.key(RB, True) == [(DEFAULT_ACTIONS[SELECT], True), (DEFAULT_ACTIONS[RB], True)]
