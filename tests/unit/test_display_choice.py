"""O que a aba Tela e som oferece e pede, sem GTK: modos, resoluções, taxas, escalas, a principal e o nome do perfil."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from display_support import laptop, laptop_only, place, state, tv
from ui.common.display_choice import DisplayChoice, size_text

LAPTOP, TV = "eDP-1-1", "HDMI-0"
ICONS = Path(__file__).resolve().parents[2] / "src/resources/icons"


@pytest.fixture(autouse=True)
def portuguese():
    import i18n
    i18n.set_language("pt_BR")


def choice(now, mode=None):
    """`mode`: o que a pessoa escolheu, pelo nome."""
    made = DisplayChoice()
    made.take(now)
    if mode:
        made.choose_arrangement(next(each for each in made.arrangements() if made.mode_text(each) == mode))
    return made


def sizes(made):
    return [size_text(each) for each in made.sizes]


def test_trocar_a_resolucao_mostra_as_taxas_dela():
    made = choice(laptop_only())
    made.choose_size(sizes(made).index("1280 × 720"))
    assert ([each.rate for each in made.modes], made.can_apply) == ([144.0], True)
    made.choose_size(sizes(made).index("1920 × 1080"))
    assert not made.can_apply, "voltou ao que está em uso"


def test_a_direita_sempre_aumenta():
    """A seta da direita passa ao próximo da lista: na resolução, na taxa e na escala, ele é o maior."""
    made = choice(laptop_only(tv()), "Segunda Tela")
    assert sizes(made) == ["1280 × 720", "1920 × 1080", "3840 × 2160"]
    assert ([each.rate for each in made.modes], made.scales) == ([30.0, 60.0], [1.0, 2.0, 3.0])
    assert (made.size_index, made.rate_index) == (2, 1), "a TV começa na maior"


def test_a_escala_escolhida_e_a_pedida_e_outra_resolucao_a_refaz():
    made = choice(laptop_only(tv()), "Segunda Tela")
    assert (made.scales, made.scales[made.scale_index]) == ([1.0, 2.0, 3.0], 2.0)
    made.choose_scale(2)
    assert made.target == (place(TV, "3840x2160@60.0", scale=3.0),)
    made.choose_size(sizes(made).index("1920 × 1080"))
    assert made.scales[made.scale_index] == 1.0


def test_estendidas_a_escala_muda_nas_duas_quando_o_sistema_exige_a_mesma():
    made = choice(laptop_only(tv(), same_scale=True), "Estender")
    assert made.scales == [1.0, 2.0], "as que as duas aceitam"
    made.choose_scale(1)
    assert [each.scale for each in made.target] == [2.0, 2.0]


def test_com_uma_escala_por_tela_cada_uma_oferece_e_muda_a_dela():
    made = choice(laptop_only(tv(), same_scale=False, layout_mode=3), "Estender")
    made.choose_monitor(made.active().index(TV))
    assert made.scales == [1.0, 2.0, 3.0]
    made.choose_scale(2)
    assert [(each.connectors[0], each.scale) for each in made.target] == [(LAPTOP, 1.0), (TV, 3.0)]
    assert made.own_scales == [LAPTOP, TV]
    made.choose_scale(1, LAPTOP)
    assert [made.scales_of(each) for each in (LAPTOP, TV)] == [([1.0, 2.0], 1), ([1.0, 2.0, 3.0], 2)]
    assert made.editing == TV, "a escala de outra tela muda sem trocar a que se ajusta"


def test_duplicar_comeca_em_100_e_muda_as_duas():
    made = choice(laptop_only(tv()), "Duplicar")
    assert (made.scales[made.scale_index], sizes(made)) == (1.0, ["1280 × 720", "1920 × 1080"])
    made.choose_scale(1)
    assert made.target[0].scale == 2.0
    made.choose_size(0)
    assert made.target[0].outputs == ((LAPTOP, "1280x720@144.0"), (TV, "1280x720@60.0"))


def test_duas_telas_iguais_se_distinguem_pela_porta():
    made = choice(laptop_only(tv(), tv(connector="HDMI-1-1")))
    assert "Só LG TV (HDMI-1-1)" in [made.mode_text(each) for each in made.arrangements()]


def test_o_nome_do_perfil_diz_a_tela_de_fora_e_como_elas_ficam():
    now = laptop_only(replace(tv(), product="LG TV SSCR2", name="LG Electronics LG TV SSCR2"))
    names = []
    for option in choice(now).arrangements():
        made = choice(now)
        made.choose_arrangement(option)
        names.append(made.profile_name())
    assert names == ["LG TV notebook", "LG TV", "LG TV Estender", "LG TV Duplicar"]
    assert choice(laptop_only()).profile_name() == "notebook"


def test_os_modos_que_as_telas_nao_permitem_tambem_se_mostram():
    alone = choice(laptop_only())
    assert alone.arrangements() == []
    assert [alone.mode_text(each) for each in alone.shown_arrangements()] == ["Tela Embutida", "Segunda Tela", "Estender", "Duplicar"]
    assert len({alone.mode_icon(each) for each in alone.shown_arrangements()}) == 4
    both = choice(laptop_only(tv()))
    assert both.shown_arrangements() == both.arrangements()
    odd = choice(laptop_only(replace(tv(), modes=tv().modes[:1])))      # nenhuma resolução em comum
    assert [each.kind for each in odd.shown_arrangements() if each not in odd.arrangements()] == ["duplicate"]


def test_cada_modo_tem_o_seu_desenho():
    made = choice(laptop_only(tv()))
    icons = {made.mode_icon(each) for each in made.arrangements()}
    assert len(icons) == 4 and all((ICONS / icon).is_file() for icon in icons), icons


def test_releitura_sem_mudanca_mantem_a_escolha_e_uma_tela_a_menos_a_refaz():
    now = laptop_only(tv())
    made = choice(now, "Estender")
    assert not made.take(now) and made.can_apply
    assert made.take(laptop_only()) and not made.can_apply
    assert (made.arrangements(), made.editing) == ([], LAPTOP)


def test_conjunto_que_nao_se_monta_aqui_so_e_mostrado():
    mixed = state(laptop(), tv("1920x1080@60.0"), tv(connector="HDMI-1-1"), layout=[
        place(LAPTOP, "1920x1080@144.0"), place(TV, "1920x1080@60.0", x=1920, primary=False)])
    made = choice(mixed)
    assert (made.arrangement, made.can_apply, made.editable, sizes(made)) == (None, False, False, ["1920 × 1080"])


def test_com_a_tv_apagada_os_modos_dela_se_marcam_e_continuam_escolhiveis():
    made = choice(laptop_only(tv()), "Estender")
    made.tv_away = tv().connector
    assert [made.mode_text(each) for each in made.arrangements() if made.wakes_tv(each)] == ["Segunda Tela", "Estender", "Duplicar"]
    assert made.can_apply
    made.tv_away = None
    assert not any(made.wakes_tv(each) for each in made.arrangements())
