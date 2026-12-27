"""Regras dos monitores: o que vale, o que é gravado e o que dispara."""
from __future__ import annotations

import pytest

from config import schema
from system.displays.automation_rules import (
    CONNECTED, DISCONNECTED, PROFILE, Rule, Seen, monitor_rules, profile_rules, rules_from_json, rules_to_json,
)

TV, DESK = "GSM|LG TV|1", "DEL|U2720|7"
ON = Rule(CONNECTED, monitor=TV, monitor_name="LG TV", load="tvpai", script="tv.sh")
OFF = Rule(DISCONNECTED, monitor=TV, monitor_name="LG TV", load="notebook")
ACTIVE = Rule(PROFILE, profile="tvpai", script="som.sh")


def test_vao_e_voltam_do_json():
    rules = (ON, OFF, ACTIVE)
    assert rules_from_json(rules_to_json(rules)) == rules


@pytest.mark.parametrize("raw", [
    None, "x", [None, 3], [{}], [{"event": "outro", "monitor": TV, "script": "a"}],
    [{"event": CONNECTED, "monitor": TV}], [{"event": CONNECTED, "script": "a"}],
    [{"event": CONNECTED, "monitor": TV, "script": "../a"}], [{"event": CONNECTED, "monitor": TV, "script": ".a"}],
    [{"event": PROFILE, "profile": "a"}], [{"event": PROFILE, "profile": "a", "script": "b", "load": "c"}],
    [{"event": CONNECTED, "monitor": TV, "script": 5}], [{"event": CONNECTED, "monitor": TV, "script": "/"}],
    [{"event": CONNECTED, "monitor": TV, "script": "scripts/a.sh"}], [{"event": CONNECTED, "monitor": TV, "script": "/a\0b"}],
])
def test_regra_que_nao_faz_sentido_e_ignorada(raw):
    assert rules_from_json(raw) == ()


@pytest.mark.parametrize("script", ["tv.sh", "musicas 2011.txt~", "/srv/Meus scripts/tv.sh"])
def test_o_script_e_um_caminho_ou_o_nome_das_regras_antigas(script):
    raw = [{"event": CONNECTED, "monitor": TV, "monitor_name": "LG TV", "script": script}]
    assert rules_to_json(rules_from_json(raw)) == raw, "a regra antiga não é reescrita"


def test_configuracao_de_antes_fica_sem_regras_e_sem_mudar_de_formato():
    data = schema.normalize({"config_version": schema.CONFIG_VERSION, "applications": []})
    assert (data["display_rules"], data["config_version"]) == ([], schema.CONFIG_VERSION)
    kept = schema.normalize({**data, "display_rules": rules_to_json([ON, ON]) + [{"event": "?"}]})
    assert kept["display_rules"] == rules_to_json([ON])


def test_conectar_e_desconectar():
    rules = (OFF, ON)
    assert [each.rule for each in monitor_rules(rules, Seen(), frozenset({TV, DESK}))] == [ON]
    assert [each.rule for each in monitor_rules(rules, Seen(frozenset({TV})), frozenset())] == [OFF]
    assert monitor_rules(rules, Seen(frozenset({TV})), frozenset({TV, DESK})) == []


def test_perfil_ativado_uma_vez_por_conjunto_de_monitores():
    here = frozenset({TV})
    assert [each.rule for each in profile_rules((ON, ACTIVE), Seen(here, ""), here, "tvpai")] == [ACTIVE]
    assert profile_rules((ACTIVE,), Seen(here, "tvpai"), here, "tvpai") == []
    assert profile_rules((ACTIVE,), Seen(frozenset(), "tvpai"), here, "tvpai") != [], "a TV voltou"
    assert profile_rules((ACTIVE,), Seen(here, ""), here, "") == []
