"""Regras "quando um monitor conecta, desconecta ou um perfil é ativado": puras, sem o sistema.

O monitor é reconhecido pelo aparelho (`Monitor.identity`), não pela porta.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

CONNECTED, DISCONNECTED, PROFILE = "connected", "disconnected", "profile"
EVENTS = (CONNECTED, DISCONNECTED, PROFILE)


@dataclass(frozen=True)
class Rule:
    event: str
    monitor: str = ""                        # a identidade; vazia quando o evento é um perfil
    monitor_name: str = ""                   # para mostrar com ele desconectado
    profile: str = ""                        # o perfil cuja ativação se espera
    load: str = ""                           # perfil a aplicar; só quando o evento é de um monitor
    script: str = ""                         # caminho inteiro; nas regras antigas, o nome do arquivo em `paths.scripts_dir()`


@dataclass(frozen=True)
class Seen:
    """O que já foi tratado: os monitores e o último perfil ativo com eles."""
    monitors: frozenset[str] = frozenset()
    profile: str = ""


@dataclass(frozen=True)
class Fired:
    """Uma regra que disparou."""
    rule: Rule
    event: str


def is_file_name(name: str) -> bool:
    return bool(name) and "/" not in name and "\0" not in name and not name.startswith(".")


def is_script(value: str) -> bool:
    return is_file_name(value) or value.startswith("/") and value.strip("/") != "" and "\0" not in value


def valid(rule: Rule) -> bool:
    if rule.event not in EVENTS or (rule.script and not is_script(rule.script)):
        return False
    if rule.event == PROFILE:
        return bool(rule.profile and rule.script) and not rule.load      # um perfil que chama outro não teria fim
    return bool(rule.monitor and (rule.load or rule.script))


def rules_from_json(raw) -> tuple[Rule, ...]:
    """As regras válidas e sem repetição; o resto é ignorado."""
    found = []
    for item in raw if isinstance(raw, list) else ():
        if not isinstance(item, dict):
            continue
        rule = Rule(**{key: item[key] if isinstance(item.get(key), str) else ""
                       for key in ("event", "monitor", "monitor_name", "profile", "load", "script")})
        if valid(rule) and rule not in found:
            found.append(rule)
    return tuple(found)


def rules_to_json(rules: Iterable[Rule]) -> list[dict]:
    return [{key: value for key, value in vars(rule).items() if value} for rule in rules]


def monitor_rules(rules: Iterable[Rule], before: Seen, monitors: frozenset[str]) -> list[Fired]:
    """As que disparam com a chegada ou a saída de monitores; as de chegada primeiro."""
    changes = {CONNECTED: monitors - before.monitors, DISCONNECTED: before.monitors - monitors}
    rules = tuple(rules)
    return [Fired(rule, event) for event in (CONNECTED, DISCONNECTED) for rule in rules
            if rule.event == event and rule.monitor in changes[event]]


def profile_rules(rules: Iterable[Rule], before: Seen, monitors: frozenset[str], active: str) -> list[Fired]:
    """As que disparam com o perfil ativo. Com outros monitores, o mesmo perfil conta como ativado de novo."""
    if not active or (active == before.profile and monitors == before.monitors):
        return []
    return [Fired(rule, PROFILE) for rule in rules if rule.event == PROFILE and rule.profile == active]
