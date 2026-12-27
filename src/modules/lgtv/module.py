"""O contrato de `modules/tv_contract.py`, cumprido pela TV LG."""
from __future__ import annotations

import threading

from ..tv_contract import LIMIT_S, Result, Settings, TvModule
from . import discovery, pairing, settings
from .prepare import prepare
from .session import Session
from .watch import Watch


class LgTv(TvModule):
    brand = "LG"
    code_length = 8
    copy_from = "lgtv"

    def recognizes(self, vendor: str, product: str, name: str) -> bool:
        """Os monitores da LG têm o mesmo fabricante e outro nome."""
        return vendor == "GSM" and (product or name).upper().startswith("LG TV")

    def known(self) -> pairing.Tv | None:
        return pairing.known()

    def load_settings(self) -> Settings:
        return settings.load_settings()

    def save_settings(self, chosen: Settings) -> None:
        settings.save_settings(chosen)

    def can_copy(self) -> bool:
        return pairing.lgtv_file().is_file()

    def copy(self) -> bool:
        return pairing.import_from_lgtv() is not None

    def find(self) -> tuple[str, ...]:
        return discovery.find()

    def pairing(self, host: str) -> pairing.Pairing:
        return pairing.Pairing(host)

    def prepare(self, tv, number: int, *, cancelled: threading.Event, limit: float = LIMIT_S) -> Result:
        return prepare(tv, number, cancelled=cancelled, limit=limit)

    def watch(self) -> Watch:
        return Watch()

    def session(self, tv) -> Session:
        return Session(tv)


MODULE = LgTv()
