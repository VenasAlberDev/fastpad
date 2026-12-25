"""Regras da tela "Janelas": ordem, posições prontas, ajuste e o que cada janela aceita."""
import pytest

from launcher import window_rules as rules
from launcher.rules import action_intent, controller_button_action, keyboard_key_action
from system.window_control import OpenWindow

AREA = (0, 40, 1921, 1041)
SECOND = (1921, 0, 1280, 1024)


def window(xid=1, **fields):
    return OpenWindow(xid, "Programa", "programa", "Título", fields.pop("desktop", 0), **fields)


def test_metades_e_cantos_cobrem_a_area_sem_sobra_nem_falta():
    left, right = rules.placed("left", AREA), rules.placed("right", AREA)
    assert left[0] == 0 and left[0] + left[2] == right[0] and right[0] + right[2] == 1921
    assert left[1] == right[1] == 40 and left[3] == right[3] == 1041
    corners = [rules.placed(place, AREA) for place in ("top-left", "top-right", "bottom-left", "bottom-right")]
    assert sum(width * height for _x, _y, width, height in corners) == 1921 * 1041


def test_toda_posicao_fica_dentro_da_area():
    for place in rules.PLACES:
        x, y, width, height = rules.placed(place, SECOND)
        assert 1921 <= x and 0 <= y and x + width <= 1921 + 1280 and y + height <= 1024


def test_o_monitor_e_o_que_tem_a_maior_parte_da_janela():
    assert rules.area_of((1800, 100, 1000, 500), [AREA, SECOND]) == SECOND
    assert rules.area_of((1000, 100, 1000, 500), [AREA, SECOND]) == AREA


def test_ajuste_move_cresce_e_respeita_os_limites():
    frame = (100, 100, 500, 400)
    assert rules.adjusted(frame, (10, -5), (20, 30), [AREA]) == (110, 95, 520, 430)
    assert rules.adjusted(frame, (0, 0), (-9999, -9999), [AREA])[2:] == rules.SMALLEST
    assert rules.adjusted(frame, (0, 0), (-9999, -9999), [AREA], (450, 100))[2:] == (450, rules.SMALLEST[1])
    x, y, _width, _height = rules.adjusted(frame, (9999, 9999), (0, 0), [AREA])
    assert (x, y) == (1921 - 500, 1081 - 400)
    assert rules.adjusted(frame, (-9999, -9999), (0, 0), [AREA])[:2] == (0, 40)
    assert rules.adjusted((1421, 681, 500, 400), (0, 0), (30, 20), [AREA]) == (1391, 661, 530, 420), "na borda, cresce para dentro"


def test_mover_nao_muda_o_tamanho_de_quem_ja_passa_dos_limites():
    assert rules.adjusted((100, 100, 200, 120), (10, 0), (0, 0), [AREA]) == (110, 100, 200, 120)
    assert rules.adjusted((0, 40, 3000, 2000), (0, 0), (0, 0), [AREA])[2:] == (3000, 2000)
    assert rules.adjusted((100, 100, 200, 120), (0, 0), (-50, 30), [AREA])[2:] == (200, 150), "pequena, não encolhe mais"


def test_janela_que_ja_estava_para_fora_nao_pula_para_dentro_nem_sai_mais():
    assert rules.adjusted((1700, 900, 500, 400), (-10, -10), (0, 0), [AREA])[:2] == (1690, 890)
    assert rules.adjusted((1700, 900, 500, 400), (50, 50), (0, 0), [AREA])[:2] == (1700, 900)
    assert rules.adjusted((-200, 100, 500, 400), (10, 0), (0, 0), [AREA])[0] == -190
    assert rules.adjusted((-200, 100, 500, 400), (-50, 0), (0, 0), [AREA])[0] == -200


def test_a_lista_nao_se_reordena_sozinha_e_a_nova_entra_no_comeco():
    a, b, c = window(1), window(2), window(3)
    assert rules.keep_order([a, b], [b, c, a]) == [c, a, b]
    assert rules.keep_order([], [b, a]) == [b, a]


@pytest.mark.parametrize("fields, actions, placeable", [
    ({}, ("maximize", "fullscreen", "minimize", "adjust"), True),
    ({"maximized": True, "fullscreen": True}, ("restore", "leave-fullscreen", "minimize", "adjust"), True),
    ({"can_resize": False, "can_maximize": False}, ("fullscreen", "minimize"), False),
    ({"minimized": True}, ("maximize", "fullscreen"), True),
    ({"desktop": 2}, ("maximize", "fullscreen", "minimize"), True),
    ({"desktop": None}, ("maximize", "fullscreen", "minimize", "adjust"), True),
    ({"desktop": 2, "minimized": True}, (), False),
])
def test_so_oferece_o_que_a_janela_aceita(fields, actions, placeable):
    found, places = rules.actions_for(window(**fields), 0)
    assert found == actions
    assert bool(places) is placeable


def test_botoes_e_teclas_em_cada_tela():
    codes = {"confirm": 304, "back": 305, "close": 307, "edit": 308, "start": 315, "select": 314}
    for mode, wanted in (("windows", ("close-window", "window-actions")), ("window-actions", (None, None)),
                         ("window-adjust", (None, None))):
        assert tuple(controller_button_action(codes[key], mode) for key in ("close", "edit")) == wanted
        assert tuple(keyboard_key_action(key, mode) for key in ("close", "edit")) == wanted
        settings = "settings" if mode == "windows" else None        # a lista é uma aba; o resto, passos dentro dela
        assert controller_button_action(codes["select"], mode) == keyboard_key_action("settings", mode) == settings
        assert action_intent("confirm", mode, 0) == action_intent("start", mode, 1) == "window-confirm"
        assert action_intent("back", mode, 0) == "back"
