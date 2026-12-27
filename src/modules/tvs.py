"""Que módulo de TV vale agora. É o único lugar que conhece os módulos pelo nome: uma marca nova entra em `MODULES`.

`monitors` são os conectados: de cada um se usa `identity`, `vendor`, `product` e `name`. Tudo aqui só lê arquivos.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import lgtv
from .tv_contract import Settings, TvModule

MODULES: tuple[TvModule, ...] = (lgtv.MODULE,)


@dataclass(frozen=True)
class Automatic:
    """Uma TV que o usuário mandou preparar sozinha."""
    module: TvModule
    tv: object
    settings: Settings


def connected(module: TvModule, monitors) -> str:
    """O `identity` da TV conectada que o módulo reconhece, ou ""."""
    return next((each.identity for each in monitors if module.recognizes(each.vendor, each.product, each.name)), "")


def _present(module: TvModule, monitors) -> bool:
    chosen = module.load_settings().monitor
    return bool(connected(module, monitors)) or any(each.identity == chosen for each in monitors)


def paired(monitors=()) -> TvModule | None:
    """O de uma TV pareada; com mais de uma, a que está conectada."""
    found = [each for each in MODULES if each.known() is not None]
    return next((each for each in found if _present(each, monitors)), found[0] if found else None)


def choose(monitors=()) -> TvModule | None:
    """O da TV pareada e conectada; senão, o de uma conectada, que falta parear; senão, o da pareada."""
    found = paired(monitors)
    if found is not None and _present(found, monitors):
        return found
    return next((each for each in MODULES if connected(each, monitors)), found)


def automatic(monitors=()) -> Automatic | None:
    """A TV pareada, de monitor conhecido e com o preparo ligado; com mais de uma, a que está conectada."""
    found = []
    for module in MODULES:
        settings = module.load_settings()
        tv = module.known() if settings.automatic and settings.monitor else None
        if tv is not None:
            found.append(Automatic(module, tv, settings))
    present = {each.identity for each in monitors}
    return next((each for each in found if each.settings.monitor in present), found[0] if found else None)
