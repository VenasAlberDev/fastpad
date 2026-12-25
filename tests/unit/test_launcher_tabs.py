"""Abas do Launcher: o passo de uma para a outra e quando LB e RB trocam."""
from launcher import tabs


def app(name, **more):
    return {"name": name, "command": f"/bin/{name}", **more}


def test_passo_para_nas_pontas():
    items = (4, 7, 9)
    assert [tabs.step_within(items, each, 1) for each in items] == [7, 9, 9]
    assert [tabs.step_within(items, each, -1) for each in items] == [4, 4, 7]
    assert tabs.step_within(items, 5, 1) == 4


def test_so_espera_ser_solto_o_botao_de_algum_atalho():
    waits = tabs.button_waits_release
    free = {"mouse_pad_combo": [316, 308]}
    assert not waits(free, 310) and not waits(free, 311)
    assert waits({**free, "applications": [app("a", shortcut_buttons=[310, 304])]}, 310)
    assert not waits({**free, "applications": [app("a", shortcut_buttons=[310, 304])]}, 311)
    assert waits({**free, "launcher_pad_combo": [311, 315]}, 311)
    assert waits({"mouse_pad_combo": [316, 311]}, 311)
