"""Regras dos monitores: resoluções, taxas e como fica o conjunto em cada modo."""
from __future__ import annotations

from dataclasses import replace

import pytest

from system.displays import rules
from system.displays.rules import DUPLICATE, EXTEND, ONLY, Arrangement, LayoutError, Placement
from display_support import laptop, laptop_only, mode, place, state, tv


def test_resolucoes_da_maior_para_a_menor_sem_repetir_nem_entrelacadas():
    only_interlaced = replace(laptop(), modes=laptop().modes + (mode(720, 576, 50.0, interlaced=True),))
    assert rules.sizes(only_interlaced) == [(1920, 1080), (1280, 720), (1024, 768)]


def test_taxas_que_apareceriam_iguais_sao_uma_so_e_a_em_uso_fica():
    twins = replace(laptop(), modes=(mode(1920, 1080, 144.0034), mode(1920, 1080, 144.0032), mode(1920, 1080, 60.0)),
                    current_mode="1920x1080@144.0032")
    assert [each.id for each in rules.rates(twins, (1920, 1080))] == ["1920x1080@144.0032", "1920x1080@60.0"]


def test_taxas_proximas_mas_diferentes_ficam_e_a_entrelacada_nao():
    assert [each.rate for each in rules.rates(tv(), (1920, 1080))] == [60.0, 59.94]
    assert [each.rate for each in rules.rates(laptop(), (1024, 768))] == [144.0]


def test_trocar_a_resolucao_mantem_a_taxa_mais_proxima():
    assert rules.mode_for_size(tv(), (3840, 2160), near=29.97).rate == 30.0
    assert rules.mode_for_size(tv(), (3840, 2160)).rate == 60.0
    with pytest.raises(LayoutError):
        rules.mode_for_size(tv(), (800, 600))


# --- quais modos aparecem ---------------------------------------------------------------------------
def test_uma_tela_nao_tem_modo_a_escolher():
    alone = laptop_only()
    assert rules.arrangements(alone) == []
    assert rules.current_arrangement(alone) == Arrangement(ONLY, "eDP-1-1")
    with pytest.raises(LayoutError):
        rules.build(alone, Arrangement(EXTEND))


def test_duas_telas_a_embutida_vem_primeiro():
    assert rules.arrangements(laptop_only(tv())) == [
        Arrangement(ONLY, "eDP-1-1"), Arrangement(ONLY, "HDMI-0"), Arrangement(EXTEND), Arrangement(DUPLICATE)]


def test_sem_resolucao_em_comum_nao_ha_duplicar():
    odd = replace(tv(), modes=(mode(1366, 768),))
    connected = laptop_only(odd)
    assert Arrangement(DUPLICATE) not in rules.arrangements(connected)
    with pytest.raises(LayoutError):
        rules.build(connected, Arrangement(DUPLICATE))


# --- montar cada modo -------------------------------------------------------------------------------
def test_so_a_tv_usa_o_modo_preferido_e_a_escala_sugerida():
    assert rules.build(laptop_only(tv()), Arrangement(ONLY, "HDMI-0")) == (
        place("HDMI-0", "3840x2160@60.0", scale=2.0),)


def test_so_uma_tela_que_nao_esta_conectada_e_recusado():
    with pytest.raises(LayoutError):
        rules.build(laptop_only(), Arrangement(ONLY, "HDMI-0"))


def test_estender_poe_a_segunda_a_direita_com_a_escala_da_principal():
    assert rules.build(laptop_only(tv()), Arrangement(EXTEND)) == (
        place("eDP-1-1", "1920x1080@144.0"),
        place("HDMI-0", "3840x2160@60.0", x=1920, primary=False))


def test_estender_com_a_tv_principal_usa_a_escala_dela_nas_duas():
    first, second = rules.build(laptop_only(tv()), Arrangement(EXTEND), primary="HDMI-0")
    assert (first.scale, second.scale) == (2.0, 2.0)
    assert (first.primary, second.primary) == (False, True)


def test_escala_que_um_modo_nao_aceita_baixa_para_uma_aceita():
    placements = rules.build(laptop_only(tv()), Arrangement(EXTEND), "HDMI-0", {"eDP-1-1": "1280x720@144.0"})
    assert {each.scale for each in placements} == {1.0}


def test_escalas_independentes_e_posicao_dividida_pela_escala():
    free = laptop_only(tv(), same_scale=False, layout_mode=rules.LAYOUT_LOGICAL)
    big = replace(free, layout=(place("eDP-1-1", "1920x1080@144.0", scale=2.0),))
    first, second = rules.build(big, Arrangement(EXTEND), scales={"HDMI-0": 2.0})
    assert (first.scale, second.scale, second.x) == (2.0, 2.0, 960)


@pytest.mark.parametrize("laptop_scale, tv_scale, x", [
    (1.0, 2.0, 3840), (1.5, 1.0, 2560), (1.25, 1.0, 3072), (1.25, 1.5, 3072), (2.0, 2.0, 1920), (1.0, 1.0, 1920)])
def test_uma_escala_por_tela_posiciona_pela_maior(laptop_scale, tv_scale, x):
    """Medido no Muffin: outra posição é recusada, "Logical monitors not adjacent"."""
    scales = (1.0, 1.25, 1.5, 2.0)
    monitors = [replace(each, modes=tuple(replace(one, scales=scales) for one in each.modes)) for each in (laptop(), tv())]
    now = state(*monitors, layout=[place("eDP-1-1", "1920x1080@144.0")], same_scale=False, layout_mode=rules.LAYOUT_ENLARGED)
    first, second = rules.build(now, Arrangement(EXTEND), scales={"eDP-1-1": laptop_scale, "HDMI-0": tv_scale})
    assert (first.scale, second.scale, second.x) == (laptop_scale, tv_scale, x)


def test_tela_de_lado_ocupa_a_altura_e_continua_de_lado():
    turned = replace(laptop_only(tv()), layout=(place("eDP-1-1", "1920x1080@144.0", transform=1),))
    first, second = rules.build(turned, Arrangement(EXTEND))
    assert (first.transform, second.transform, second.x) == (1, 0, 1080)



# --- escala -----------------------------------------------------------------------------------------
TV_4K = "3840x2160@60.0"


def tv_only(scale=2.0, **extra):
    return state(laptop(None), tv(TV_4K), layout=[place("HDMI-0", TV_4K, scale=scale)], **extra)


def test_duplicar_nao_herda_a_escala_da_tv():
    assert rules.build(tv_only(), Arrangement(DUPLICATE))[0].scale == 1.0


def test_duplicado_mantem_a_escala_escolhida_e_outra_resolucao_a_refaz():
    doubled = state(laptop(), tv("1920x1080@60.0"), layout=[Placement(0, 0, 2.0, 0, True, (
        ("eDP-1-1", "1920x1080@144.0"), ("HDMI-0", "1920x1080@60.0")))])
    assert rules.build(doubled, Arrangement(DUPLICATE))[0].scale == 2.0
    chosen = {"eDP-1-1": "1280x720@144.0", "HDMI-0": "1280x720@60.0"}
    assert rules.build(doubled, Arrangement(DUPLICATE), chosen=chosen)[0].scale == 1.0


def test_a_tela_que_volta_usa_a_escala_que_tinha():
    small = replace(tv(), modes=tuple(replace(each, scale=1.0) for each in tv().modes))      # o Muffin sugere 1
    connected = laptop_only(small)
    assert rules.build(connected, Arrangement(ONLY, "HDMI-0"))[0].scale == 1.0
    remembered = replace(connected, remembered=rules.own_scales(tv_only()))
    assert rules.build(remembered, Arrangement(ONLY, "HDMI-0"))[0].scale == 2.0


def test_ao_sair_do_duplicado_cada_tela_volta_a_resolucao_e_a_escala_que_tinha():
    before = state(laptop(), tv(TV_4K), layout=[place("eDP-1-1", "1920x1080@144.0", primary=False),
                                                place("HDMI-0", TV_4K, x=3840, scale=2.0)], same_scale=False)
    known = {"remembered": rules.own_scales(before), "extended": rules.own_scales(before), "last_modes": rules.own_modes(before)}
    doubled = state(laptop(), tv("1920x1080@60.0"), layout=[Placement(0, 0, 1.0, 0, True, (
        ("HDMI-0", "1920x1080@60.0"), ("eDP-1-1", "1920x1080@144.0")))], same_scale=False, **known)
    assert rules.own_modes(doubled) == {}
    after = {each.connectors[0]: (each.outputs[0][1], each.scale) for each in rules.build(doubled, Arrangement(EXTEND))}
    assert after == {"HDMI-0": (TV_4K, 2.0), "eDP-1-1": ("1920x1080@144.0", 1.0)}
    assert rules.build(doubled, Arrangement(ONLY, "HDMI-0"))[0].outputs == (("HDMI-0", TV_4K),)
    assert rules.build(doubled, Arrangement(DUPLICATE)) == doubled.layout, "continuar duplicado não muda nada"
    gone = replace(doubled, last_modes={tv().identity: "9x9@1"})
    assert rules.build(gone, Arrangement(ONLY, "HDMI-0"))[0].outputs == (("HDMI-0", "1920x1080@60.0"),)


def test_o_notebook_nao_fica_com_a_escala_que_a_tv_impos_ao_estender():
    both = state(laptop(), tv(TV_4K), layout=[place("eDP-1-1", "1920x1080@144.0", scale=2.0, primary=False),
                                              place("HDMI-0", TV_4K, x=1920, scale=2.0)])
    assert rules.own_scales(both) == {(tv().identity, (3840, 2160)): 2.0}
    assert rules.build(both, Arrangement(ONLY, "eDP-1-1"))[0].scale == 1.0
    assert len(rules.own_scales(replace(both, same_scale=False))) == 2


def test_escala_escolhida_e_as_que_se_oferecem():
    connected = tv_only()
    only, extend = Arrangement(ONLY, "HDMI-0"), Arrangement(EXTEND)
    assert rules.build(connected, only, scales={"HDMI-0": 3.0})[0].scale == 3.0
    assert rules.scale_options(connected, rules.build(connected, only), "HDMI-0") == [1.0, 2.0, 3.0]
    layout = rules.build(connected, extend, scales={"HDMI-0": 1.0, "eDP-1-1": 1.0})
    assert [each.scale for each in layout] == [1.0, 1.0]
    assert rules.scale_options(connected, layout, "HDMI-0") == [1.0, 2.0], "as que as duas aceitam"
    free = replace(connected, same_scale=False)
    assert rules.scale_options(free, rules.build(free, extend), "HDMI-0") == [1.0, 2.0, 3.0]


def test_duplicar_usa_a_maior_resolucao_em_comum():
    assert rules.build(laptop_only(tv()), Arrangement(DUPLICATE))[0].outputs == (
        ("eDP-1-1", "1920x1080@144.0"), ("HDMI-0", "1920x1080@60.0"))


def test_duplicar_com_resolucao_escolhida_leva_as_outras_telas_junto():
    layout = rules.build(laptop_only(tv()), Arrangement(DUPLICATE), "HDMI-0", {"HDMI-0": "1280x720@60.0"})
    assert len(layout) == 1
    assert layout[0].outputs == (("HDMI-0", "1280x720@60.0"), ("eDP-1-1", "1280x720@144.0"))


def test_duplicar_recusa_resolucao_que_so_uma_tela_tem():
    with pytest.raises(LayoutError):
        rules.build(laptop_only(tv()), Arrangement(DUPLICATE), chosen={"HDMI-0": "3840x2160@60.0"})


def test_modo_que_a_tela_nao_tem_e_recusado():
    with pytest.raises(LayoutError):
        rules.build(laptop_only(), Arrangement(ONLY, "eDP-1-1"), chosen={"eDP-1-1": "9x9@1"})


def test_tres_telas():
    third = replace(tv(connector="HDMI-1-1"), serial="2")
    connected = laptop_only(tv(), third)
    assert len(rules.arrangements(connected)) == 5
    assert [each.x for each in rules.build(connected, Arrangement(EXTEND))] == [0, 1920, 5760]
    assert len(rules.build(connected, Arrangement(DUPLICATE))[0].outputs) == 3


# --- o conjunto em uso ------------------------------------------------------------------------------
def extended(**tv_place):
    return state(laptop(), tv("1920x1080@60.0"), layout=[
        place("eDP-1-1", "1920x1080@144.0", x=1920),
        place("HDMI-0", "1920x1080@60.0", primary=False, **tv_place)])


def test_reconhece_o_modo_em_uso():
    assert rules.current_arrangement(extended()) == Arrangement(EXTEND)
    doubled = rules.build(laptop_only(tv()), Arrangement(DUPLICATE))
    both = state(laptop(), tv("1920x1080@60.0"), layout=doubled)
    assert rules.current_arrangement(both) == Arrangement(DUPLICATE)
    assert rules.same_layout(rules.build(both, Arrangement(DUPLICATE)), doubled)


def test_conjunto_misto_nao_tem_nome():
    third = replace(tv(connector="HDMI-1-1"), serial="2")
    assert rules.current_arrangement(state(laptop(), tv("1920x1080@60.0"), third, layout=extended().layout)) is None


def test_mudar_so_a_principal_nao_move_as_telas():
    before = extended()
    after = rules.build(before, Arrangement(EXTEND), primary="HDMI-0")
    assert {each.connectors[0]: (each.x, each.primary) for each in after} == {
        "HDMI-0": (0, True), "eDP-1-1": (1920, False)}
    assert not rules.same_layout(before.layout, after)


def test_uma_acima_da_outra_continua_assim_se_so_a_taxa_mudar():
    stacked = state(laptop(), tv("1920x1080@60.0"), layout=[
        place("eDP-1-1", "1920x1080@144.0"), place("HDMI-0", "1920x1080@60.0", y=1080, primary=False)])
    after = rules.build(stacked, Arrangement(EXTEND), chosen={"HDMI-0": "1920x1080@59.94"})
    assert [(each.x, each.y) for each in after] == [(0, 0), (0, 1080)]


def test_uma_acima_da_outra_continua_assim_ao_mudar_a_resolucao():
    stacked = state(laptop(), tv("1920x1080@60.0"), layout=[
        place("eDP-1-1", "1920x1080@144.0", y=1080), place("HDMI-0", "1920x1080@60.0", primary=False)])
    after = rules.build(stacked, Arrangement(EXTEND), chosen={"HDMI-0": "3840x2160@60.0"})
    assert {each.connectors[0]: (each.x, each.y) for each in after} == {"HDMI-0": (0, 0), "eDP-1-1": (0, 2160)}


def test_a_arrumacao_em_que_uma_tela_ficaria_solta_vira_lado_a_lado():
    """O Muffin recusa telas que não se encostam."""
    corner = state(laptop(), tv("1920x1080@60.0"), replace(tv("1920x1080@60.0", connector="HDMI-1"), serial="2"), layout=[
        place("eDP-1-1", "1920x1080@144.0"), place("HDMI-1", "1920x1080@60.0", x=1920, primary=False),
        place("HDMI-0", "1920x1080@60.0", y=1080, primary=False)])
    after = rules.build(corner, Arrangement(EXTEND), chosen={"HDMI-0": "3840x2160@60.0"})
    assert {each.connectors[0]: (each.x, each.y) for each in after} == {"eDP-1-1": (0, 0), "HDMI-0": (1920, 0), "HDMI-1": (5760, 0)}


def test_duas_telas_iguais_mantem_cada_uma_a_sua_escala():
    """Há monitores que dão todos o mesmo número de série."""
    twins = state(tv("1920x1080@60.0"), tv("1920x1080@60.0", connector="HDMI-1"), same_scale=False, layout=[
        place("HDMI-0", "1920x1080@60.0"), place("HDMI-1", "1920x1080@60.0", x=1920, scale=2.0, primary=False)])
    assert {each.connectors[0]: each.scale for each in rules.build(twins, Arrangement(EXTEND))} == {"HDMI-0": 1.0, "HDMI-1": 2.0}


def test_tela_a_esquerda_continua_a_esquerda_ao_mudar_a_resolucao():
    after = rules.build(extended(), Arrangement(EXTEND), chosen={"HDMI-0": "3840x2160@60.0"})
    assert {each.connectors[0]: each.x for each in after} == {"HDMI-0": 0, "eDP-1-1": 3840}


def test_sem_mudanca_o_conjunto_e_o_mesmo_em_qualquer_ordem():
    before = extended()
    assert rules.same_layout(rules.build(before, rules.current_arrangement(before)), before.layout)


def test_identidade_nao_depende_da_porta():
    assert tv(connector="HDMI-0").identity == tv(connector="DP-3").identity


def switched(own, *layout):
    """As duas telas com a opção de uma escala por tela ligada (`own`) ou não."""
    return state(laptop("1920x1080@144.0"), tv("3840x2160@60.0"), layout=layout, same_scale=not own,
                 layout_mode=rules.LAYOUT_ENLARGED if own else rules.LAYOUT_PHYSICAL)


SIDE = place("eDP-1-1", "1920x1080@144.0"), place("HDMI-0", "3840x2160@60.0", x=1920, primary=False)


def test_ao_trocar_a_opcao_as_telas_continuam_encostadas():
    small = replace(SIDE[0], scale=1.0), replace(SIDE[1], scale=2.0, x=3840)         # a mesa é contada pela maior escala
    assert rules.carried(switched(True, *small), switched(False)) == SIDE
    assert rules.carried(switched(False, *SIDE), switched(True)) == SIDE
    both = tuple(replace(each, scale=2.0) for each in SIDE)
    assert rules.carried(switched(False, *both), switched(True)) == both


def test_ao_trocar_a_opcao_uma_acima_da_outra_continua_acima():
    above = replace(SIDE[1], x=0, y=0, scale=2.0), replace(SIDE[0], x=960, y=2160)
    assert [(each.x, each.y, each.scale) for each in rules.carried(switched(True, *above), switched(False))] == [
        (0, 0, 1.0), (960, 2160, 1.0)]


def test_ao_trocar_a_opcao_so_uma_e_duplicada_ficam_e_a_desconectada_e_recusada():
    alone = (replace(SIDE[1], x=0, primary=True, scale=2.0),)
    assert rules.carried(switched(False, *alone), switched(True)) == alone
    mirror = (Placement(0, 0, 1.0, 0, True, (("eDP-1-1", "1920x1080@144.0"), ("HDMI-0", "1920x1080@60.0"))),)
    assert rules.carried(switched(False, *mirror), switched(True)) == mirror
    with pytest.raises(LayoutError):
        rules.carried(switched(False, *SIDE), laptop_only())


def test_as_escalas_conhecidas_voltam_e_as_telas_continuam_encostadas():
    now = switched(True, replace(SIDE[0], scale=1.0), replace(SIDE[1], scale=2.0, x=3840))
    known = {(tv().identity, (3840, 2160)): 1.0, (tv().identity, (1920, 1080)): 3.0}
    assert [(each.x, each.scale) for each in rules.with_known_scales(now, known)] == [(0, 1.0), (1920, 1.0)]
    assert rules.with_known_scales(now, {}) == now.layout


def test_duplicadas_nao_seguem_a_escala_conhecida():
    mirror = Placement(0, 0, 1.0, 0, True, (("eDP-1-1", "1920x1080@144.0"), ("HDMI-0", "1920x1080@60.0")))
    assert rules.with_known_scales(switched(True, mirror), {(laptop().identity, (1920, 1080)): 2.0}) == (mirror,)


def test_duplicadas_voltam_com_a_escala_do_conjunto():
    """O Muffin deixa nelas a escala da TV sozinha em 4K."""
    outputs = (("HDMI-0", "1920x1080@60.0"), ("eDP-1-1", "1920x1080@144.0"))
    at = lambda scale, given=outputs: Placement(0, 0, scale, 0, True, given)
    assert rules.with_known_scales(switched(True, at(2.0)), {}) == (at(1.0),), "nunca vista: a sugerida"
    known = rules.own_scales(switched(True, at(2.0, outputs[::-1])))
    assert rules.with_known_scales(switched(True, at(1.0)), known) == (at(2.0),), "a escolhida, em qualquer ordem"

def test_a_escala_volta_mesmo_se_outro_programa_deixou_um_vao_entre_as_telas():
    """A tampa aberta em Estender: o notebook volta em 200%, com a metade da largura, e a TV fica onde estava."""
    gap = place("eDP-1-1", "1920x1080@144.0", scale=2.0, primary=False), place("HDMI-0", TV_4K, x=3840, scale=2.0)
    now, sizes = switched(True, *gap), {(laptop().identity, (1920, 1080)): 1.0}
    assert rules.with_known_scales(now, sizes) == (replace(gap[0], scale=1.0), gap[1])
    assert [each.x for each in rules.with_known_scales(now, {})] == [0, 1920], "sem escala a devolver, o vão também se fecha"
    assert [each.x for each in rules.build(now, Arrangement(EXTEND))] == [0, 1920]


def scale_of(layout, connector="HDMI-0"):
    return next(each.scale for each in layout if each.connectors == (connector,))


def test_com_uma_escala_por_tela_estender_herda_a_da_tela_sozinha_ate_a_pessoa_escolher_outra():
    key = (tv().identity, (3840, 2160))
    doubled = replace(switched(True, Placement(0, 0, 1.0, 0, True, (
        ("HDMI-0", "1920x1080@60.0"), ("eDP-1-1", "1920x1080@144.0")))), last_modes={tv().identity: TV_4K})
    alone = replace(doubled, remembered={key: 2.0})
    extend = Arrangement(EXTEND)
    assert scale_of(rules.build(doubled, extend)) == 1.0, "nunca vista: 100%, e não a que o Muffin sugere"
    assert scale_of(rules.build(alone, extend)) == 2.0
    assert scale_of(rules.build(replace(alone, extended={key: 1.0}), extend)) == 1.0
    on_tv = switched(True, place("HDMI-0", TV_4K, scale=2.0))
    assert scale_of(rules.build(on_tv, extend)) == 2.0, "a que já está na tela continua"
    assert scale_of(rules.build(replace(on_tv, extended={key: 1.0}), extend)) == 1.0, "a escolhida em Estender passa na frente"


def test_de_estender_cada_tela_sozinha_volta_a_escala_dela():
    key, only = (tv().identity, (3840, 2160)), Arrangement(ONLY, "HDMI-0")
    now = switched(True, SIDE[0], SIDE[1])                   # as duas em 100%
    assert scale_of(rules.build(replace(now, remembered={key: 2.0}, extended={key: 1.0}), only)) == 2.0
    assert scale_of(rules.build(now, only)) == 1.0, "nunca vista sozinha: a que está na tela"
    assert scale_of(rules.build(replace(now, remembered={key: 2.0}), Arrangement(EXTEND))) == 1.0, "já em Estender, nada muda"
