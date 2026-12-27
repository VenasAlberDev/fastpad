"""Uma TV de outra marca, em memória: cumpre o contrato (`modules/tv_contract.py`) e difere da LG no que uma marca pode diferir.

Não tem luz, o código é de 4 algarismos, e não há de onde copiar a autorização. Nada de rede nem de arquivos.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from display_support import tv
from modules.tv_contract import (CANCELLED, DONE, OFF, OTHER, SHOWS, SILENT, TIMEOUT, Look, Refused, Result, Settings, TvModule, TvPairing, TvSession,
                                 TvWatch, Unreachable, Volume)

CODE, HOST = "4321", "10.0.0.9"


def other_tv(current=None, connector="HDMI-0"):
    """O monitor dela, como o Muffin o diz."""
    return replace(tv(current, connector), vendor="ACM", product="ACME VISION", name="Acme Vision 50")


@dataclass(frozen=True)
class Known:
    name: str = "Acme Sala"


class OtherTv(TvModule):
    """O módulo e a TV num objeto só; `on`, `shown` e o resto são mudados pelo teste."""
    brand, code_length = "Acme", 4

    def __init__(self, paired=True):
        self.tv, self.settings = Known() if paired else None, Settings()
        self.on, self.wakes, self.shown, self.level, self.muted = True, True, "home", 15, False
        self.prepared = []

    def recognizes(self, vendor, product, name):
        return vendor == "ACM"

    def known(self):
        return self.tv

    def load_settings(self):
        return self.settings

    def save_settings(self, settings):
        self.settings = settings

    def find(self):
        return (HOST,)

    def pairing(self, host):
        return _Pairing(self)

    def prepare(self, tv, number, *, cancelled, limit=60.0):
        self.prepared.append(number)
        if cancelled.is_set():
            return Result(CANCELLED, 0.0, 0)
        if not self.on and not self.wakes:
            return Result(TIMEOUT, limit, 1)
        self.on, self.shown = True, f"input-{number}"
        return Result(DONE, 0.0, 0)

    def watch(self):
        return _Watch(self)

    def session(self, tv):
        return _Session(self)


class _Pairing(TvPairing):
    def __init__(self, module):
        self._module = module

    def start(self):
        if not self._module.on:
            raise Unreachable("off")
        return True

    def finish(self, code=""):
        if code != CODE:
            raise Refused("wrong code")
        self._module.tv = Known()
        return self._module.tv

    def close(self):
        pass


class _Watch(TvWatch):
    def __init__(self, module):
        self._module = module

    def look(self, tv, number):
        if not self._module.on:
            return Look(OFF if self._module.wakes else SILENT)
        return Look(SHOWS) if self._module.shown == f"input-{number}" else Look(OTHER, self._module.shown)

    def close(self):
        pass


class _Session(TvSession):
    def __init__(self, module):
        self._module = module

    def close(self):
        pass

    def _awake(self):
        if not self._module.on:
            raise Unreachable("off")
        return self._module

    def elsewhere(self, number):
        shown = self._awake().shown
        return "" if shown == f"input-{number}" else shown

    def go_back(self, where):
        self._awake().shown = where or "home"

    def volume(self):
        return Volume(self._awake().level, self._module.muted, True)

    def set_volume(self, percent):
        self._awake().level = percent

    def set_muted(self, muted):
        self._awake().muted = muted
