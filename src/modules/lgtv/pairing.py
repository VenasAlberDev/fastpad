"""A TV conhecida: endereço, MACs e a chave que ela deu, em `paths.module_dir("lgtv")/tv.json`, só do usuário.

A chave nunca vai para o log nem para o `config.json`.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..tv_contract import TvError, TvPairing
from . import files
from .connection import PORT, Connection
from .session import Session

LOG = logging.getLogger("fastpad.lgtv")

CONSENT_S = 60.0                             # quanto a pessoa tem para aceitar na TV, quando não há código
MAC = re.compile(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}")


@dataclass(frozen=True)
class Tv:
    host: str
    key: str = field(repr=False)
    macs: tuple[str, ...] = ()               # a de cabo e a do Wi-Fi: a TV acorda pela que estiver em uso
    name: str = ""
    signed: bool = True                      # há TVs que recusam o cadastro assinado
    port: int = PORT
    secure: bool = True


def tv_file() -> Path:
    return files.path_of("tv.json")


def known() -> Tv | None:
    """A TV pareada, ou None."""
    data = files.read(tv_file())
    host, key = data.get("host"), data.get("key")
    if not _text(host) or not _text(key):
        return None
    name = data.get("name")
    return Tv(host, key, _macs(data.get("macs")), name if isinstance(name, str) else "", data.get("signed") is not False)


def save(tv: Tv) -> None:
    files.write(tv_file(), {"host": tv.host, "key": tv.key, "macs": list(tv.macs), "name": tv.name, "signed": tv.signed})


def lgtv_file() -> Path:
    """O arquivo do comando `lgtv` (lgtvremote-cli): só lido, nunca mudado."""
    return Path.home() / ".config" / "lgtvremote" / "devices.json"


def import_from_lgtv() -> Tv | None:
    """Copia para o FastPad a autorização que o `lgtv` já tem, a da TV padrão dele. None: não há o que copiar."""
    data = files.read(lgtv_file())
    devices = data.get("devices")
    devices = {host: each for host, each in devices.items() if isinstance(each, dict)} if isinstance(devices, dict) else {}
    host = data.get("default") if data.get("default") in devices else next(iter(devices), None)
    if host is None or not _text(devices[host].get("client_key")):
        return None
    device = devices[host]
    name = device.get("name")
    tv = Tv(host, device["client_key"], _macs([device.get("mac"), device.get("wifi_mac")]),
            name if isinstance(name, str) else "", device.get("lg_uses_unsigned_registration") is not True)
    save(tv)
    LOG.info("LG TV authorization copied from lgtv")
    return tv


def moved(tv: Tv, host: str) -> Tv:
    """A mesma TV noutro endereço; gravada, se ainda é ela a pareada."""
    found, now = replace(tv, host=host), known()
    if now is not None and now.key == tv.key:
        save(found)
        LOG.info("The LG TV has another address; saved")
    return found


class Pairing(TvPairing):
    """O pareamento: `start` faz a TV mostrar o código, e `finish` o manda e grava a TV. Feche com `close`."""

    def __init__(self, host: str, *, port: int = PORT, secure: bool = True, answer: float = 10.0):
        self._tv, self._answer = Tv(host, "", port=port, secure=secure), answer
        self._connection: Connection | None = None

    def start(self) -> bool:
        """False: não há código, a pessoa aceita na própria TV. Há TVs que recusam o cadastro assinado, ou se calam."""
        try:
            return self._ask(signed=True)
        except TvError as exc:
            LOG.info("LG TV pairing without the signature: %s", exc)
            return self._ask(signed=False)

    def _ask(self, *, signed: bool) -> bool:
        self.close()
        self._tv = replace(self._tv, signed=signed)
        self._connection = Connection(self._tv, answer=self._answer, register=False)
        return self._connection.ask_pairing(signed=signed)

    def finish(self, code: str = "") -> Tv:
        """O código errado é um `TvError`: comece de novo, que a TV mostra outro."""
        if self._connection is None:
            raise TvError("the pairing was closed")
        try:
            key = self._connection.confirm_pairing(code, self._answer if code else CONSENT_S)
        finally:
            self.close()
        before = known()
        tv = replace(self._tv, key=key)
        if before is not None and before.host == tv.host:    # pareada de novo: sem o endereço, não haveria como ligá-la
            tv = replace(tv, macs=before.macs, name=before.name)
        save(tv)                             # já vale; o que falta só serve para ligá-la e mostrar o nome
        with Session(tv) as session:
            for part, read in (("macs", lambda: _macs(list(session.macs()))), ("name", session.model)):
                try:
                    tv = replace(tv, **{part: read()})
                except TvError as exc:
                    LOG.warning("The LG TV did not say its %s: %s", part, exc)
        save(tv)
        LOG.info("LG TV paired")
        return tv

    def close(self) -> None:
        connection, self._connection = self._connection, None
        if connection is not None:
            connection.close()


def _text(value) -> bool:
    return isinstance(value, str) and bool(value)


def _macs(values) -> tuple[str, ...]:
    found = [each.lower().replace("-", ":") for each in values if isinstance(each, str)] if isinstance(values, list) else []
    return tuple(dict.fromkeys(each for each in found if MAC.fullmatch(each)))
