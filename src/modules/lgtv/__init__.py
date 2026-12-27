"""TV LG (webOS) pela rede: liga, troca a entrada, lê e muda a luz do painel e o volume. Aqui está a porta do módulo.

O FastPad só usa `MODULE`, por `modules/tvs.py`; o resto da porta serve aos testes do próprio módulo.
"""
from ..tv_contract import (CANCELLED, DENIED, DONE, NOT_AUTHORIZED, OFF, OTHER, SHOWS, SILENT, TIMEOUT, Look, NotAuthorized, Refused, Result,
                           Settings, TvError, Unreachable, Volume)
from .discovery import find
from .module import MODULE
from .pairing import Pairing, Tv, import_from_lgtv, known, save
from .prepare import prepare
from .session import Session
from .settings import load_settings, save_settings
from .watch import Watch

__all__ = ["CANCELLED", "DENIED", "DONE", "MODULE", "NOT_AUTHORIZED", "OFF", "OTHER", "SHOWS", "SILENT", "TIMEOUT", "Look", "NotAuthorized",
           "Pairing", "Refused", "Result", "Session", "Settings", "Tv", "TvError", "Unreachable", "Volume", "Watch", "find", "import_from_lgtv",
           "known", "load_settings", "prepare", "save", "save_settings"]
