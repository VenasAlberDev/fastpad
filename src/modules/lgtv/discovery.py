"""Achar a TV na rede de casa: quem atende na porta dela e, já pareada, para que endereço ela foi.

A busca do padrão (SSDP) não serve: o firewall do Mint, ligado, descarta as respostas.
"""
from __future__ import annotations

import ipaddress
import logging
import socket
import time
from concurrent.futures import ThreadPoolExecutor

from ..tv_contract import TvError
from .connection import PORT, Connection

LOG = logging.getLogger("fastpad.lgtv")

NEIGHBOURS = "/proc/net/arp"
REACH_S = 0.7
WORKERS = 64
ANSWER_S = 1.0                               # o que as máquinas da rede levam para dizer o MAC


def find(*, around: str = "", port: int = PORT, secure: bool = True) -> tuple[str, ...]:
    """Os endereços que falam como uma TV LG. Desligada, ela não aparece."""
    hosts = _network(around or _own_address())
    with ThreadPoolExecutor(WORKERS) as pool:
        found = pool.map(lambda host: _speaks(host, port, secure), hosts)
        return tuple(host for host, speaks in zip(hosts, found) if speaks)


def _speaks(host: str, port: int, secure: bool) -> bool:
    from .pairing import Tv
    try:
        Connection(Tv(host, "", port=port, secure=secure), reach=REACH_S, answer=3.0, register=False).close()
    except TvError:
        return False
    return True


def locate(tv, *, neighbours: str = NEIGHBOURS, answer: float = ANSWER_S) -> str:
    """O endereço de agora de quem tem um dos MACs da TV; "" se nenhum outro."""
    if not tv.macs:
        return ""
    found = _host_of(tv, neighbours)
    if not found:
        _call(_network(tv.host))
        time.sleep(answer)
        found = _host_of(tv, neighbours)
    return found


def _host_of(tv, neighbours: str) -> str:
    try:
        with open(neighbours, encoding="ascii", errors="replace") as stream:
            rows = [line.split() for line in stream]
    except OSError:
        return ""
    return next((row[0] for row in rows if len(row) > 3 and row[2] != "0x0" and row[3].lower() in tv.macs
                 and row[0] != tv.host), "")


def _call(hosts) -> None:
    """Um pacote vazio para cada um: para mandá-lo, o sistema pergunta o MAC de quem o recebe."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as stream:
        for host in hosts:
            try:
                stream.sendto(b"", (host, 9))
            except OSError as exc:
                LOG.debug("Neighbour not asked: %s", exc)


def _own_address() -> str:
    """O deste computador na rede. Nada é mandado: num UDP, conectar só escolhe a saída."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as stream:
        try:
            stream.connect(("192.0.2.1", 9))
            return stream.getsockname()[0]
        except OSError:
            return ""


def _network(address: str) -> tuple[str, ...]:
    """Os 254 endereços em volta, só numa rede particular."""
    try:
        if not ipaddress.IPv4Address(address).is_private:
            return ()
    except ValueError:
        return ()
    return tuple(str(each) for each in ipaddress.ip_network(f"{address}/24", strict=False).hosts())
