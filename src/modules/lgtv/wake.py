"""Wake-on-LAN: o pacote que liga a TV desligada."""
from __future__ import annotations

import logging
import socket

LOG = logging.getLogger("fastpad.lgtv")

PORTS = (9, 7)


def packet(mac: str) -> bytes:
    return b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16


def targets(host: str) -> tuple[str, ...]:
    """A rede inteira e o último endereço: desligada, a TV pode não ter mais nenhum."""
    parts = host.split(".")
    around = (".".join(parts[:3] + ["255"]),) if len(parts) == 4 else ()
    return (*around, "255.255.255.255", host)


def wake(tv) -> bool:
    """Manda e não espera; diz se algum pacote saiu."""
    sent = False
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as stream:
        stream.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for mac in tv.macs:
            for port in PORTS:
                for target in targets(tv.host):
                    try:
                        stream.sendto(packet(mac), (target, port))
                        sent = True
                    except OSError as exc:
                        LOG.debug("Wake-on-LAN not sent: %s", exc)
    return sent
